// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of the KosmicKrisp MetalFX request (patch 0019) and of the reported GPU (patch
 * 0018). It loads the driver library directly, so it needs no Wine, no loader, and no window.
 * It does not run in `just check`: it needs an Apple GPU.
 *
 * Build and run (macOS 26.5 or later on Apple silicon):
 *
 *   cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-metalfx.c -o "$TMPDIR/kk-metalfx"
 *   KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx"
 *   MTL_DEBUG_LAYER=1 KK_DRIVER=... "$TMPDIR/kk-metalfx"
 *
 * Set EXPECT_GPU_VENDOR_ID and EXPECT_GPU_DEVICE_ID (hexadecimal) and EXPECT_GPU_DRIVER_VERSION
 * (the raw number in decimal) together with the LMISXH_AKMOCL_KK_GPU_* variables to check
 * patch 0018. Prints "kk-metalfx: ok" and exits 0 when every check passes.
 */

#define VK_NO_PROTOTYPES
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

/* The request the driver takes. Keep in step with struct kk_metalfx_request in
 * src/kosmickrisp/vulkan/kk_cmd_metalfx.c (patch 0019) and with the DXMT patch's nvngx_vulkan.cpp. */
#define METALFX_MAGIC 0x584D5746u
enum { UPSCALE = 1, RELEASE = 2 };
enum { RESET_HISTORY = 1 << 2 };
typedef struct {
    uint32_t size, operation, flags, reserved;
    uint64_t feature, color, depth, motion, exposure, output;
    uint32_t input_width, input_height;
    float jitter_x, jitter_y, motion_scale_x, motion_scale_y, pre_exposure;
    uint32_t reserved2;
} Request;
_Static_assert(sizeof(Request) == 96, "the request is 96 bytes");

#define DRIVER_INFO_MARKER ", AKMOCL MetalFX"
enum { LOW = 256, HIGH = 512 };

#define FAIL(...) do { printf("kk-metalfx: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)

static PFN_vkGetInstanceProcAddr get_instance_proc;
static VkInstance instance;
static VkPhysicalDevice gpu;
static VkDevice device;
static VkQueue queue;
static VkCommandPool pool;
static VkPhysicalDeviceMemoryProperties memory;
static VkBuffer staging;
static uint8_t *staging_data;

#define DEVICE_FUNCTIONS(X) \
    X(vkCreateImage) X(vkGetImageMemoryRequirements) X(vkAllocateMemory) X(vkBindImageMemory) \
    X(vkCreateBuffer) X(vkGetBufferMemoryRequirements) X(vkBindBufferMemory) X(vkMapMemory) \
    X(vkCmdCopyBufferToImage) X(vkCmdCopyImageToBuffer) X(vkCmdClearColorImage) X(vkCmdPushConstants) \
    X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkQueueSubmit) X(vkQueueWaitIdle) \
    X(vkAllocateCommandBuffers) X(vkResetCommandBuffer) X(vkGetDeviceQueue) X(vkCreateCommandPool)
#define DECLARE(name) static PFN_##name name;
DEVICE_FUNCTIONS(DECLARE)

static uint32_t memory_type(uint32_t bits, VkMemoryPropertyFlags want)
{
    for (uint32_t i = 0; i < memory.memoryTypeCount; i++)
        if ((bits & (1u << i)) && (memory.memoryTypes[i].propertyFlags & want) == want) return i;
    FAIL("no memory type for %x", want);
}

static VkImage make_image(VkFormat format, uint32_t w, uint32_t h, VkImageUsageFlags usage)
{
    VkImageCreateInfo info = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = format,
        .extent = {w, h, 1}, .mipLevels = 1, .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL,
        .usage = usage | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
    };
    VkImage image;
    CHECK(vkCreateImage(device, &info, NULL, &image));
    VkMemoryRequirements need;
    vkGetImageMemoryRequirements(device, image, &need);
    VkMemoryAllocateInfo alloc = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
        .memoryTypeIndex = memory_type(need.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT),
    };
    VkDeviceMemory mem;
    CHECK(vkAllocateMemory(device, &alloc, NULL, &mem));
    CHECK(vkBindImageMemory(device, image, mem, 0));
    return image;
}

static VkCommandBuffer new_command_buffer(void)
{
    VkCommandBufferAllocateInfo info = {
        .sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
        .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1,
    };
    VkCommandBuffer cmd;
    CHECK(vkAllocateCommandBuffers(device, &info, &cmd));
    return cmd;
}

static void begin(VkCommandBuffer cmd)
{
    VkCommandBufferBeginInfo info = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO};
    CHECK(vkResetCommandBuffer(cmd, 0));
    CHECK(vkBeginCommandBuffer(cmd, &info));
}

static void submit_and_wait(VkCommandBuffer cmd)
{
    VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .commandBufferCount = 1, .pCommandBuffers = &cmd};
    CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
    CHECK(vkQueueWaitIdle(queue));
}

static void end_submit_wait(VkCommandBuffer cmd)
{
    CHECK(vkEndCommandBuffer(cmd));
    submit_and_wait(cmd);
}

static VkBufferImageCopy full_copy(uint32_t w, uint32_t h, VkImageAspectFlags aspect)
{
    return (VkBufferImageCopy){.imageSubresource = {aspect, 0, 0, 1}, .imageExtent = {w, h, 1}};
}

static void upload(VkImage image, const void *data, size_t size, uint32_t w, uint32_t h, VkImageAspectFlags aspect)
{
    VkCommandBuffer cmd = new_command_buffer();
    VkBufferImageCopy region = full_copy(w, h, aspect);
    memcpy(staging_data, data, size);
    begin(cmd);
    vkCmdCopyBufferToImage(cmd, staging, image, VK_IMAGE_LAYOUT_GENERAL, 1, &region);
    end_submit_wait(cmd);
}

static const uint8_t *readback(VkImage image, uint32_t w, uint32_t h)
{
    VkCommandBuffer cmd = new_command_buffer();
    VkBufferImageCopy region = full_copy(w, h, VK_IMAGE_ASPECT_COLOR_BIT);
    memset(staging_data, 0xCD, (size_t)w * h * 4);
    begin(cmd);
    vkCmdCopyImageToBuffer(cmd, image, VK_IMAGE_LAYOUT_GENERAL, staging, 1, &region);
    end_submit_wait(cmd);
    return staging_data;
}

static void clear(VkImage image)
{
    VkCommandBuffer cmd = new_command_buffer();
    VkClearColorValue black = {{0, 0, 0, 0}};
    VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    begin(cmd);
    vkCmdClearColorImage(cmd, image, VK_IMAGE_LAYOUT_GENERAL, &black, 1, &range);
    end_submit_wait(cmd);
}

/* Dark grey with a white square of `side` pixels at x0, vertically centred. */
static void draw(uint8_t *p, uint32_t w, uint32_t h, uint32_t x0, uint32_t side)
{
    for (uint32_t y = 0; y < h; y++)
        for (uint32_t x = 0; x < w; x++) {
            int inside = x >= x0 && x < x0 + side && y >= h / 2 - side / 2 && y < h / 2 + side / 2;
            uint8_t *q = p + ((size_t)y * w + x) * 4;
            q[0] = q[1] = q[2] = inside ? 255 : 20;
            q[3] = 255;
        }
}

static void bright_span(const uint8_t *p, uint32_t w, uint32_t h, int *first, int *last)
{
    *first = *last = -1;
    for (uint32_t x = 0; x < w; x++)
        if (p[((size_t)(h / 2) * w + x) * 4] > 128) {
            if (*first < 0) *first = (int)x;
            *last = (int)x;
        }
}

/* Mean absolute difference of the red channel against the same picture drawn at the output
 * size, with the square's edges within `slack` pixels of the reference left out. */
static double mean_error(const uint8_t *out, uint32_t w, uint32_t h, uint32_t x0, uint32_t side, uint32_t slack)
{
    uint8_t *reference = malloc((size_t)w * h * 4);
    double sum = 0;
    uint64_t count = 0;
    draw(reference, w, h, x0, side);
    for (uint32_t y = 0; y < h; y++)
        for (uint32_t x = 0; x < w; x++) {
            int near_edge = (x + slack >= x0 && x <= x0 + slack) || (x + slack >= x0 + side && x <= x0 + side + slack) ||
                            (y + slack >= h / 2 - side / 2 && y <= h / 2 - side / 2 + slack) ||
                            (y + slack >= h / 2 + side / 2 && y <= h / 2 + side / 2 + slack);
            if (near_edge) continue;
            size_t i = ((size_t)y * w + x) * 4;
            sum += abs((int)out[i] - (int)reference[i]);
            count++;
        }
    free(reference);
    return sum / (double)count;
}

typedef struct { VkImage color, depth, motion, output; } Frame;

static Request request(const Frame *f, uint64_t feature, uint32_t flags, uint32_t input)
{
    return (Request){
        .size = sizeof(Request), .operation = UPSCALE, .flags = flags, .feature = feature,
        .color = (uint64_t)f->color, .depth = (uint64_t)f->depth, .motion = (uint64_t)f->motion,
        .output = (uint64_t)f->output, .input_width = input, .input_height = input,
        .motion_scale_x = 1.0f, .motion_scale_y = 1.0f, .pre_exposure = 1.0f,
    };
}

static void record(VkCommandBuffer cmd, const Request *rq)
{
    vkCmdPushConstants(cmd, VK_NULL_HANDLE, METALFX_MAGIC, 0, sizeof(*rq), rq);
}

/* Runs `frames` upscales of the same input, as the scaler accumulates over time. */
static void upscale(const Frame *f, uint64_t feature, uint32_t input, int frames)
{
    VkCommandBuffer cmd = new_command_buffer();
    for (int i = 0; i < frames; i++) {
        Request rq = request(f, feature, i == 0 ? RESET_HISTORY : 0, input);
        begin(cmd);
        record(cmd, &rq);
        end_submit_wait(cmd);
    }
}

static void expect_span(const char *what, const uint8_t *out, uint32_t w, uint32_t h, int first, int last, int slack)
{
    int got_first, got_last;
    bright_span(out, w, h, &got_first, &got_last);
    printf("%s: the square comes out at %d..%d (expected %d..%d)\n", what, got_first, got_last, first, last);
    if (abs(got_first - first) > slack || abs(got_last - last) > slack) FAIL("%s: the square is in the wrong place", what);
}

static void expect_error(const char *what, double error, double limit)
{
    printf("%s: mean error against the reference %.2f (limit %.1f)\n", what, error, limit);
    if (error > limit) FAIL("%s: the picture differs from the reference", what);
}

static int has_extension(const char *name)
{
    PFN_vkEnumerateDeviceExtensionProperties list =
        (PFN_vkEnumerateDeviceExtensionProperties)get_instance_proc(instance, "vkEnumerateDeviceExtensionProperties");
    uint32_t n = 0;
    list(gpu, NULL, &n, NULL);
    VkExtensionProperties *all = calloc(n, sizeof(*all));
    list(gpu, NULL, &n, all);
    int found = 0;
    for (uint32_t i = 0; i < n; i++) found |= strcmp(all[i].extensionName, name) == 0;
    free(all);
    return found;
}

static void open_device(const char *driver, int *has_marker)
{
    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("%s did not load: %s", driver, dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-metalfx",
                             .pEngineName = "none", .apiVersion = VK_API_VERSION_1_1};
    VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    CHECK(create_instance(&ici, NULL, &instance));

    PFN_vkEnumeratePhysicalDevices enumerate = (PFN_vkEnumeratePhysicalDevices)get_instance_proc(instance, "vkEnumeratePhysicalDevices");
    PFN_vkGetPhysicalDeviceProperties2 properties2 = (PFN_vkGetPhysicalDeviceProperties2)get_instance_proc(instance, "vkGetPhysicalDeviceProperties2");
    PFN_vkGetPhysicalDeviceMemoryProperties memory_properties = (PFN_vkGetPhysicalDeviceMemoryProperties)get_instance_proc(instance, "vkGetPhysicalDeviceMemoryProperties");
    PFN_vkGetPhysicalDeviceQueueFamilyProperties families = (PFN_vkGetPhysicalDeviceQueueFamilyProperties)get_instance_proc(instance, "vkGetPhysicalDeviceQueueFamilyProperties");
    PFN_vkCreateDevice create_device = (PFN_vkCreateDevice)get_instance_proc(instance, "vkCreateDevice");
    PFN_vkGetDeviceProcAddr device_proc = (PFN_vkGetDeviceProcAddr)get_instance_proc(instance, "vkGetDeviceProcAddr");
    uint32_t n = 1;
    if (enumerate(instance, &n, &gpu) < 0 || !n) FAIL("no GPU");

    VkPhysicalDeviceDriverProperties driver_props = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_DRIVER_PROPERTIES};
    VkPhysicalDeviceProperties2 props = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_PROPERTIES_2, .pNext = &driver_props};
    properties2(gpu, &props);
    printf("gpu: %s, vendor %04x, device %04x, driverVersion %u (%u.%u), driverInfo \"%s\"\n",
           props.properties.deviceName, props.properties.vendorID, props.properties.deviceID,
           props.properties.driverVersion, props.properties.driverVersion >> 22,
           (props.properties.driverVersion >> 14) & 0xff, driver_props.driverInfo);
    const char *vendor = getenv("EXPECT_GPU_VENDOR_ID"), *id = getenv("EXPECT_GPU_DEVICE_ID"), *version = getenv("EXPECT_GPU_DRIVER_VERSION");
    if (vendor && props.properties.vendorID != strtoul(vendor, NULL, 16)) FAIL("the vendor id should be %s", vendor);
    if (id && props.properties.deviceID != strtoul(id, NULL, 16)) FAIL("the device id should be %s", id);
    if (version && props.properties.driverVersion != strtoul(version, NULL, 10)) FAIL("the driver version should be %s", version);
    *has_marker = strstr(driver_props.driverInfo, DRIVER_INFO_MARKER) != NULL;

    /* Streamline's interposer adds these two to every device it creates. */
    if (!has_extension("VK_KHR_timeline_semaphore")) FAIL("no VK_KHR_timeline_semaphore");
    if (!has_extension("VK_KHR_push_descriptor")) FAIL("no VK_KHR_push_descriptor");
    printf("extensions: VK_KHR_timeline_semaphore and VK_KHR_push_descriptor are exposed\n");

    memory_properties(gpu, &memory);
    uint32_t count = 16;
    VkQueueFamilyProperties family_props[16];
    families(gpu, &count, family_props);
    uint32_t family = 0;
    for (uint32_t i = 0; i < count; i++)
        if (family_props[i].queueFlags & VK_QUEUE_GRAPHICS_BIT) { family = i; break; }
    float priority = 1.0f;
    VkDeviceQueueCreateInfo qci = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = family, .queueCount = 1, .pQueuePriorities = &priority};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qci};
    CHECK(create_device(gpu, &dci, NULL, &device));
#define LOAD(name) name = (PFN_##name)device_proc(device, #name); if (!name) FAIL("no " #name);
    DEVICE_FUNCTIONS(LOAD)
    vkGetDeviceQueue(device, family, 0, &queue);
    VkCommandPoolCreateInfo cpi = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
                                   .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = family};
    CHECK(vkCreateCommandPool(device, &cpi, NULL, &pool));

    VkBufferCreateInfo bci = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = HIGH * HIGH * 4,
                              .usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    CHECK(vkCreateBuffer(device, &bci, NULL, &staging));
    VkMemoryRequirements need;
    vkGetBufferMemoryRequirements(device, staging, &need);
    VkMemoryAllocateInfo alloc = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
                                  .memoryTypeIndex = memory_type(need.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)};
    VkDeviceMemory mem;
    CHECK(vkAllocateMemory(device, &alloc, NULL, &mem));
    CHECK(vkBindBufferMemory(device, staging, mem, 0));
    CHECK(vkMapMemory(device, mem, 0, VK_WHOLE_SIZE, 0, (void **)&staging_data));
}

static Frame make_frame(uint32_t input, uint32_t output, int with_depth_and_motion)
{
    Frame f = {0};
    f.color = make_image(VK_FORMAT_R8G8B8A8_UNORM, input, input, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    f.output = make_image(VK_FORMAT_R8G8B8A8_UNORM, output, output, VK_IMAGE_USAGE_STORAGE_BIT | VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    if (with_depth_and_motion) {
        f.depth = make_image(VK_FORMAT_D32_SFLOAT, input, input, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT);
        f.motion = make_image(VK_FORMAT_R16G16_SFLOAT, input, input, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
        float *depths = malloc((size_t)input * input * sizeof(float));
        for (size_t i = 0; i < (size_t)input * input; i++) depths[i] = 0.5f;
        upload(f.depth, depths, (size_t)input * input * 4, input, input, VK_IMAGE_ASPECT_DEPTH_BIT);
        free(depths);
        uint32_t *still = calloc((size_t)input * input, 4);
        upload(f.motion, still, (size_t)input * input * 4, input, input, VK_IMAGE_ASPECT_COLOR_BIT);
        free(still);
    }
    uint8_t *pixels = malloc((size_t)input * input * 4);
    draw(pixels, input, input, input * 3 / 8, input / 4);
    upload(f.color, pixels, (size_t)input * input * 4, input, input, VK_IMAGE_ASPECT_COLOR_BIT);
    free(pixels);
    return f;
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to the path of libvulkan_kosmickrisp.dylib");
    int has_marker;
    open_device(driver, &has_marker);
    if (!has_marker) FAIL("driverInfo lacks \"%s\"; MetalFX's temporal scaler is not available here", DRIVER_INFO_MARKER);

    /* 1. Super resolution: the 64-pixel square at 96..159 of 256 comes out at 192..319 of 512. */
    Frame sr = make_frame(LOW, HIGH, 1);
    upscale(&sr, 1, LOW, 4);
    const uint8_t *out = readback(sr.output, HIGH, HIGH);
    expect_span("super resolution", out, HIGH, HIGH, 192, 319, 4);
    expect_error("super resolution", mean_error(out, HIGH, HIGH, 192, 128, 8), 8.0);

    /* 2. The same request in a command buffer recorded once and submitted twice, with the
     * output cleared in between: the driver replays the recording. */
    VkCommandBuffer replay = new_command_buffer();
    Request rq = request(&sr, 1, 0, LOW);
    begin(replay);
    record(replay, &rq);
    CHECK(vkEndCommandBuffer(replay));
    for (int pass = 0; pass < 2; pass++) {
        clear(sr.output);
        if (readback(sr.output, HIGH, HIGH)[(HIGH / 2 * HIGH + 256) * 4] != 0) FAIL("replay: the output was not cleared");
        submit_and_wait(replay);
        expect_span(pass ? "replay, second submission" : "replay, first submission", readback(sr.output, HIGH, HIGH), HIGH, HIGH, 192, 319, 4);
    }

    /* 3. Dynamic resolution: only 224x224 of the 256x256 colour texture is in use and fills
     * the output, so the square (96..159 of the 224) comes out at 219..365. The effect made for
     * feature 1 is kept; the part in use does not make it again. */
    upscale(&sr, 1, 224, 4);
    expect_span("render subrect", readback(sr.output, HIGH, HIGH), HIGH, HIGH, 219, 365, 6);

    /* 4. Without depth and motion MetalFX cannot run; the part in use is blitted to all of the
     * output, so the square comes out at 219..365 again. */
    Frame blit = make_frame(LOW, HIGH, 0);
    upscale(&blit, 2, 224, 1);
    expect_span("fallback blit", readback(blit.output, HIGH, HIGH), HIGH, HIGH, 219, 365, 4);

    Request release = {.size = sizeof(Request), .operation = RELEASE, .feature = 1};
    VkCommandBuffer cmd = new_command_buffer();
    begin(cmd);
    record(cmd, &release);
    release.feature = 2;
    record(cmd, &release);
    end_submit_wait(cmd);
    printf("kk-metalfx: ok\n");
    return 0;
}
