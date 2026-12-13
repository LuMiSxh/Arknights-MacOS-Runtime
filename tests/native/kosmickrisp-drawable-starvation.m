// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of KosmicKrisp patch 0030 (a present never waits for a drawable). A CAMetalLayer hands a
 * drawable back about every 8 ms once presented drawables are in flight, so a program that presents faster
 * than that runs the pool dry. The old driver blocked in vkQueuePresentKHR for each drawable; the patched
 * driver defers the present and shows it as soon as the layer hands a drawable back.
 *
 * Two checks:
 *
 * 1. Speed. The program presents 240 frames as fast as it can in two patterns, one image at a time and four
 *    images acquired before any of them is presented (Streamline's pattern, which also comes round to the
 *    image of a deferred present). vkQueuePresentKHR must return in 2 ms on average, the driver must never
 *    lose the queue (a wait for idle with a timeout), and a swapchain with a deferred present must be
 *    destroyed cleanly. With LMISXH_AKMOCL_KK_DRAWABLE_WAIT_MS=40 this fails.
 *
 * 2. A deferred present is shown once a drawable frees, without another present. The program replaces
 *    -[CAMetalDrawable present] of the layer's drawable class with a probe that records the call and keeps the
 *    drawable instead of showing it, so the pool stays dry for as long as the program wants. It presents as
 *    many frames as the layer has drawables (each is taken and kept), then two more, which find no drawable and
 *    are deferred, the second replacing the first. Then it lets one drawable go. The deferred present must reach
 *    the layer, from a thread of the driver and not from this one, within 250 ms, and only once. A driver that
 *    shows it with the next vkQueuePresentKHR leaves it waiting and the check fails.
 *
 * Like the other native checks it needs an Apple GPU and does not run in `just check`.
 *
 *   cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-drawable-starvation.m -framework Foundation -framework QuartzCore \
 *      -framework Metal -o "$TMPDIR/kk-drawable-starvation"
 *   KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-drawable-starvation"
 *   MTL_DEBUG_LAYER=1 KK_DRIVER=... "$TMPDIR/kk-drawable-starvation"
 *
 * Prints "kk-drawable-starvation: ok" and exits 0 when every check passes.
 */

#define VK_NO_PROTOTYPES
#define VK_USE_PLATFORM_METAL_EXT
#import <Metal/Metal.h>
#import <QuartzCore/CAMetalLayer.h>
#import <objc/runtime.h>
#include <dispatch/dispatch.h>
#include <dlfcn.h>
#include <pthread.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <vulkan/vulkan.h>

#define FAIL(...) do { printf("kk-drawable-starvation: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)
#define IMAGES 4
#define FRAMES 240
#define MAX_AHEAD 4
#define MAX_MEAN_PRESENT_MS 2.0
#define MAX_SHOW_MS 250
#define ONE_SECOND_NS 1000000000ull

static PFN_vkGetInstanceProcAddr get_instance_proc;

#define LOAD(var, instance, name) var = (PFN_##name)get_instance_proc(instance, #name); \
    if (!var) FAIL("no " #name)

/* Vulkan entry points, loaded once. */
static PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR surface_caps;
static PFN_vkGetPhysicalDeviceSurfaceFormatsKHR surface_formats;
static PFN_vkCreateMetalSurfaceEXT create_surface;
static PFN_vkGetDeviceQueue get_queue;
static PFN_vkCreateSwapchainKHR create_swapchain;
static PFN_vkDestroySwapchainKHR destroy_swapchain;
static PFN_vkGetSwapchainImagesKHR get_images;
static PFN_vkAcquireNextImageKHR acquire;
static PFN_vkQueuePresentKHR queue_present;
static PFN_vkQueueSubmit queue_submit;
static PFN_vkQueueWaitIdle queue_wait_idle;
static PFN_vkDeviceWaitIdle device_wait_idle;
static PFN_vkBeginCommandBuffer begin_cmd;
static PFN_vkEndCommandBuffer end_cmd;
static PFN_vkCmdPipelineBarrier barrier;
static PFN_vkCmdClearColorImage clear;
static PFN_vkWaitForFences wait_fences;
static PFN_vkResetFences reset_fences;
static PFN_vkResetCommandBuffer reset_cmd;

static VkInstance instance;
static VkPhysicalDevice gpu;
static VkDevice device;
static VkQueue queue;
static VkCommandBuffer cmds[MAX_AHEAD];
static VkSemaphore acquired[MAX_AHEAD], rendered[MAX_AHEAD];
static VkFence done[MAX_AHEAD];

struct swap {
    CAMetalLayer *layer;
    VkSurfaceKHR surface;
    VkSwapchainKHR swapchain;
    VkImage images[8];
};

/* The present probe: counts the calls of -[CAMetalDrawable present] and keeps the drawables. */
static atomic_int shown_total, shown_off_thread;
static dispatch_semaphore_t shown_signal;
static NSMutableArray *kept;
static pthread_mutex_t kept_lock = PTHREAD_MUTEX_INITIALIZER;
static pthread_t main_thread;

static void install_present_probe(void)
{
    CAMetalLayer *layer = [CAMetalLayer layer];
    layer.device = MTLCreateSystemDefaultDevice();
    layer.drawableSize = CGSizeMake(256, 128);
    id<CAMetalDrawable> sample = [layer nextDrawable];
    if (!sample) FAIL("the layer gave no drawable to find its class");
    shown_signal = dispatch_semaphore_create(0);
    kept = [NSMutableArray array];
    IMP probe = imp_implementationWithBlock(^(id drawable) {
        pthread_mutex_lock(&kept_lock);
        [kept addObject:drawable];
        pthread_mutex_unlock(&kept_lock);
        if (!pthread_equal(pthread_self(), main_thread)) atomic_fetch_add(&shown_off_thread, 1);
        atomic_fetch_add(&shown_total, 1);
        dispatch_semaphore_signal(shown_signal);
    });
    class_replaceMethod([(NSObject *)sample class], @selector(present), probe, "v@:");
}

/* Waits until the layer has had want presents, for at most MAX_SHOW_MS. Returns the time it took in ms, or -1. */
static double wait_for_presents(int want)
{
    const uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    while (atomic_load(&shown_total) < want) {
        const uint64_t spent = clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start;
        if (spent >= MAX_SHOW_MS * 1000000ull) return -1;
        dispatch_semaphore_wait(shown_signal, dispatch_time(DISPATCH_TIME_NOW, MAX_SHOW_MS * 1000000ll - spent));
    }
    return (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start) / 1e6;
}

static void make_swapchain(struct swap *sw)
{
    sw->layer = [CAMetalLayer layer];
    VkMetalSurfaceCreateInfoEXT sci = {.sType = VK_STRUCTURE_TYPE_METAL_SURFACE_CREATE_INFO_EXT,
                                       .pLayer = sw->layer};
    CHECK(create_surface(instance, &sci, NULL, &sw->surface));

    VkSurfaceCapabilitiesKHR caps;
    CHECK(surface_caps(gpu, sw->surface, &caps));
    if (caps.maxImageCount >= IMAGES) FAIL("surface now allows %d images; the test no longer exercises the clamp", IMAGES);
    uint32_t format_count = 1;
    VkSurfaceFormatKHR format;
    VkResult formats = surface_formats(gpu, sw->surface, &format_count, &format);
    if ((formats != VK_SUCCESS && formats != VK_INCOMPLETE) || format_count == 0) FAIL("no surface format");

    VkSwapchainCreateInfoKHR sc = {.sType = VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR, .surface = sw->surface,
        .minImageCount = IMAGES, .imageFormat = format.format, .imageColorSpace = format.colorSpace,
        .imageExtent = {256, 128}, .imageArrayLayers = 1,
        .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
        .imageSharingMode = VK_SHARING_MODE_EXCLUSIVE, .preTransform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR,
        .compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR, .presentMode = VK_PRESENT_MODE_FIFO_KHR, .clipped = VK_TRUE};
    CHECK(create_swapchain(device, &sc, NULL, &sw->swapchain));

    uint32_t image_count = 0;
    CHECK(get_images(device, sw->swapchain, &image_count, NULL));
    if (image_count < IMAGES) FAIL("swapchain has %u images, expected at least %d", image_count, IMAGES);
    if (image_count > 8) FAIL("too many images");
    CHECK(get_images(device, sw->swapchain, &image_count, sw->images));
}

static uint32_t acquire_into(struct swap *sw, int slot, int frame)
{
    uint32_t index;
    CHECK(wait_fences(device, 1, &done[slot], VK_TRUE, 5 * ONE_SECOND_NS));
    CHECK(reset_fences(device, 1, &done[slot]));
    VkResult got = acquire(device, sw->swapchain, 5 * ONE_SECOND_NS, acquired[slot], VK_NULL_HANDLE, &index);
    if (got != VK_SUCCESS && got != VK_SUBOPTIMAL_KHR) FAIL("acquire of frame %d returned %d", frame, got);
    return index;
}

/* Clears the acquired image and presents it. Returns the time vkQueuePresentKHR took in ms. */
static double render_and_present(struct swap *sw, int slot, int frame, uint32_t index)
{
    CHECK(reset_cmd(cmds[slot], 0));
    VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                                   .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
    CHECK(begin_cmd(cmds[slot], &bi));
    VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
    VkImageMemoryBarrier to_dst = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
        .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
        .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
        .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = sw->images[index], .subresourceRange = range};
    barrier(cmds[slot], VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &to_dst);
    VkClearColorValue color = {.float32 = {(frame % 60) / 60.0f, 0.25f, 0.5f, 1.0f}};
    clear(cmds[slot], sw->images[index], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &color, 1, &range);
    VkImageMemoryBarrier to_present = to_dst;
    to_present.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
    to_present.dstAccessMask = 0;
    to_present.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
    to_present.newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
    barrier(cmds[slot], VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0, 0, NULL, 0, NULL, 1, &to_present);
    CHECK(end_cmd(cmds[slot]));

    VkPipelineStageFlags wait_stage = VK_PIPELINE_STAGE_TRANSFER_BIT;
    VkSubmitInfo si = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1, .pWaitSemaphores = &acquired[slot],
        .pWaitDstStageMask = &wait_stage, .commandBufferCount = 1, .pCommandBuffers = &cmds[slot],
        .signalSemaphoreCount = 1, .pSignalSemaphores = &rendered[slot]};
    CHECK(queue_submit(queue, 1, &si, done[slot]));
    VkPresentInfoKHR pi = {.sType = VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1,
        .pWaitSemaphores = &rendered[slot], .swapchainCount = 1, .pSwapchains = &sw->swapchain, .pImageIndices = &index};
    uint64_t start = clock_gettime_nsec_np(CLOCK_UPTIME_RAW);
    VkResult presented = queue_present(queue, &pi);
    double ms = (clock_gettime_nsec_np(CLOCK_UPTIME_RAW) - start) / 1e6;
    if (presented != VK_SUCCESS && presented != VK_SUBOPTIMAL_KHR) FAIL("present of frame %d returned %d", frame, presented);
    return ms;
}

static void destroy_swap(struct swap *sw)
{
    CHECK(queue_wait_idle(queue));
    destroy_swapchain(device, sw->swapchain, NULL);
    CHECK(device_wait_idle(device));
}

/* "one image at a time" acquires, renders and presents each frame; "four ahead" acquires four images, then
 * renders and presents them in order. Both run faster than the layer returns drawables. */
static void check_present_speed(struct swap *sw)
{
    static const int ahead_of[2] = {1, MAX_AHEAD};
    static const char *const pattern[2] = {"one image at a time", "four ahead"};
    for (int mode = 0; mode < 2; mode++) {
        const int ahead = ahead_of[mode];
        double present_ms_total = 0.0, present_ms_max = 0.0;
        int presents = 0;
        for (int frame = 0; frame < FRAMES; frame += ahead) {
            uint32_t index[MAX_AHEAD];
            for (int s = 0; s < ahead; s++) index[s] = acquire_into(sw, s, frame + s);
            for (int s = 0; s < ahead; s++) {
                double ms = render_and_present(sw, s, frame + s, index[s]);
                present_ms_total += ms;
                if (ms > present_ms_max) present_ms_max = ms;
                presents++;
            }
        }
        printf("kk-drawable-starvation: %s: %d presents, vkQueuePresentKHR took %.2f ms on average, %.1f ms at most\n",
               pattern[mode], presents, present_ms_total / presents, present_ms_max);
        if (present_ms_total / presents > MAX_MEAN_PRESENT_MS)
            FAIL("%s: vkQueuePresentKHR took %.2f ms on average, over %.1f ms: it waits for drawables", pattern[mode],
                 present_ms_total / presents, MAX_MEAN_PRESENT_MS);
        CHECK(wait_fences(device, ahead, done, VK_TRUE, 5 * ONE_SECOND_NS));
    }
}

/* Takes every drawable of a fresh layer, defers two presents, frees one drawable and expects the newer
 * deferred present at the layer within MAX_SHOW_MS, from another thread, with no present of ours. */
static void check_deferred_present_shown_by_driver(struct swap *sw)
{
    const int drawables = (int)sw->layer.maximumDrawableCount;
    int frame = 0;
    for (; frame < drawables; frame++) {
        render_and_present(sw, frame % MAX_AHEAD, frame, acquire_into(sw, frame % MAX_AHEAD, frame));
        if (wait_for_presents(frame + 1) < 0)
            FAIL("present %d of %d did not reach the layer within %d ms: a deferred present waits for the next present",
                 frame + 1, drawables, MAX_SHOW_MS);
    }
    /* Every drawable of the layer is now kept by the probe: the next presents find none. */
    for (; frame < drawables + 2; frame++)
        render_and_present(sw, frame % MAX_AHEAD, frame, acquire_into(sw, frame % MAX_AHEAD, frame));
    if (atomic_load(&shown_total) != drawables)
        FAIL("a present reached the layer while it had no drawable left: %d shown", atomic_load(&shown_total));
    const int off_thread_before = atomic_load(&shown_off_thread);

    pthread_mutex_lock(&kept_lock);
    [kept removeLastObject];
    pthread_mutex_unlock(&kept_lock);
    double took = wait_for_presents(drawables + 1);
    if (took < 0)
        FAIL("the deferred present was not shown within %d ms of a drawable freeing: it waits for the next present",
             MAX_SHOW_MS);
    if (atomic_load(&shown_off_thread) != off_thread_before + 1)
        FAIL("the deferred present was shown by the thread that presents, not by the driver in the background");
    if (atomic_load(&shown_total) != drawables + 1)
        FAIL("%d presents reached the layer, expected %d: the deferred presents were not reduced to the newest",
             atomic_load(&shown_total), drawables + 1);
    printf("kk-drawable-starvation: deferred present shown %.1f ms after a drawable freed\n", took);

    pthread_mutex_lock(&kept_lock);
    [kept removeAllObjects];
    pthread_mutex_unlock(&kept_lock);
}

int main(void)
{
    main_thread = pthread_self();
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to the path of libvulkan_kosmickrisp.dylib");
    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("dlopen: %s", dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-drawable-starvation",
                             .apiVersion = VK_API_VERSION_1_2};
    const char *instance_extensions[] = {VK_KHR_SURFACE_EXTENSION_NAME, VK_EXT_METAL_SURFACE_EXTENSION_NAME};
    VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app,
                                .enabledExtensionCount = 2, .ppEnabledExtensionNames = instance_extensions};
    CHECK(create_instance(&ici, NULL, &instance));

    PFN_vkEnumeratePhysicalDevices enumerate;
    PFN_vkGetPhysicalDeviceQueueFamilyProperties queue_families;
    PFN_vkCreateDevice create_device;
    PFN_vkGetDeviceProcAddr get_device_proc;
    LOAD(enumerate, instance, vkEnumeratePhysicalDevices);
    LOAD(queue_families, instance, vkGetPhysicalDeviceQueueFamilyProperties);
    LOAD(create_device, instance, vkCreateDevice);
    LOAD(get_device_proc, instance, vkGetDeviceProcAddr);
    LOAD(create_surface, instance, vkCreateMetalSurfaceEXT);
    LOAD(surface_caps, instance, vkGetPhysicalDeviceSurfaceCapabilitiesKHR);
    LOAD(surface_formats, instance, vkGetPhysicalDeviceSurfaceFormatsKHR);

    uint32_t gpu_count = 1;
    VkResult listed = enumerate(instance, &gpu_count, &gpu);
    if ((listed != VK_SUCCESS && listed != VK_INCOMPLETE) || gpu_count == 0) FAIL("no physical device");

    uint32_t family_count = 1;
    VkQueueFamilyProperties family;
    queue_families(gpu, &family_count, &family);
    if (!(family.queueFlags & VK_QUEUE_GRAPHICS_BIT)) FAIL("queue family 0 has no graphics");

    float priority = 1.0f;
    VkDeviceQueueCreateInfo qci = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = 0,
                                   .queueCount = 1, .pQueuePriorities = &priority};
    const char *device_extensions[] = {VK_KHR_SWAPCHAIN_EXTENSION_NAME};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1,
                              .pQueueCreateInfos = &qci, .enabledExtensionCount = 1,
                              .ppEnabledExtensionNames = device_extensions};
    CHECK(create_device(gpu, &dci, NULL, &device));

#define DLOAD(var, name) var = (PFN_##name)get_device_proc(device, #name); if (!var) FAIL("no " #name)
    DLOAD(get_queue, vkGetDeviceQueue);
    DLOAD(create_swapchain, vkCreateSwapchainKHR);
    DLOAD(destroy_swapchain, vkDestroySwapchainKHR);
    DLOAD(get_images, vkGetSwapchainImagesKHR);
    DLOAD(acquire, vkAcquireNextImageKHR);
    DLOAD(queue_present, vkQueuePresentKHR);
    DLOAD(queue_submit, vkQueueSubmit);
    DLOAD(queue_wait_idle, vkQueueWaitIdle);
    DLOAD(device_wait_idle, vkDeviceWaitIdle);
    DLOAD(begin_cmd, vkBeginCommandBuffer);
    DLOAD(end_cmd, vkEndCommandBuffer);
    DLOAD(barrier, vkCmdPipelineBarrier);
    DLOAD(clear, vkCmdClearColorImage);
    DLOAD(wait_fences, vkWaitForFences);
    DLOAD(reset_fences, vkResetFences);
    DLOAD(reset_cmd, vkResetCommandBuffer);
    PFN_vkCreateCommandPool create_pool;
    PFN_vkAllocateCommandBuffers alloc_cmd;
    PFN_vkCreateSemaphore create_semaphore;
    PFN_vkCreateFence create_fence;
    DLOAD(create_pool, vkCreateCommandPool);
    DLOAD(alloc_cmd, vkAllocateCommandBuffers);
    DLOAD(create_semaphore, vkCreateSemaphore);
    DLOAD(create_fence, vkCreateFence);
    get_queue(device, 0, 0, &queue);

    VkCommandPoolCreateInfo pci = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
                                   .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VkCommandPool pool;
    CHECK(create_pool(device, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
                                       .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = MAX_AHEAD};
    CHECK(alloc_cmd(device, &cai, cmds));
    VkSemaphoreCreateInfo semi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkFenceCreateInfo fi = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO, .flags = VK_FENCE_CREATE_SIGNALED_BIT};
    for (int i = 0; i < MAX_AHEAD; i++) {
        CHECK(create_semaphore(device, &semi, NULL, &acquired[i]));
        CHECK(create_semaphore(device, &semi, NULL, &rendered[i]));
        CHECK(create_fence(device, &fi, NULL, &done[i]));
    }

    /* Everything submitted, the deferred presents included, finishes; the last present may still be deferred when
     * the swapchain is destroyed. */
    struct swap speed;
    make_swapchain(&speed);
    check_present_speed(&speed);
    destroy_swap(&speed);

    install_present_probe();
    struct swap probed;
    make_swapchain(&probed);
    check_deferred_present_shown_by_driver(&probed);
    destroy_swap(&probed);

    printf("kk-drawable-starvation: ok\n");
    return 0;
}
