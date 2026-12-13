// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of the KosmicKrisp frame interpolation request (patch 0023), which DLSS frame
 * generation maps to. It loads the driver library directly, so it needs no Wine, no loader, and
 * no window. It does not run in `just check`: it needs an Apple GPU.
 *
 * Build and run (macOS 26.5 or later on Apple silicon):
 *
 *   cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-metalfx-fi.c -o "$TMPDIR/kk-metalfx-fi"
 *   LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-metalfx-fi"
 *   MTL_DEBUG_LAYER=1 LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de KK_DRIVER=... "$TMPDIR/kk-metalfx-fi"
 *   KK_DRIVER=... "$TMPDIR/kk-metalfx-fi"    # without the variable: the request must do nothing
 *
 * Prints "kk-metalfx-fi: ok" and exits 0 when every check passes.
 */

#define VK_NO_PROTOTYPES
#include <dlfcn.h>
#include <math.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>

/* The request the driver takes. Keep in step with struct kk_metalfx_request in
 * src/kosmickrisp/vulkan/kk_cmd_metalfx.c (patches 0019 and 0023) and with the DXMT patch's nvngx_vulkan.cpp. */
#define METALFX_MAGIC 0x584D5746u
enum { RELEASE = 2, INTERPOLATE = 3 };
enum { RESET_HISTORY = 1 << 2, UI_COMPOSITED = 1 << 4, COPY_ONLY = 1 << 5 };
typedef struct {
    uint32_t size, operation, flags, reserved;
    uint64_t feature, color, depth, motion, exposure, output;
    uint32_t input_width, input_height;
    float jitter_x, jitter_y, motion_scale_x, motion_scale_y, pre_exposure;
    uint32_t reserved2;
    uint64_t ui, output_real, backbuffer;
    float delta_time, near_plane, far_plane, field_of_view, aspect_ratio;
    uint32_t mvec_width, mvec_height, reserved3;
} Request;
_Static_assert(sizeof(Request) == 152, "the request is 152 bytes");

#define SCALER_MARKER ", AKMOCL MetalFX"
#define INTERPOLATOR_MARKER ", AKMOCL FrameInterp"
enum { SIZE = 256, SMALL = 148, FRAMES = 30 };

#define FAIL(...) do { printf("kk-metalfx-fi: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)

static PFN_vkGetInstanceProcAddr get_instance_proc;
static VkInstance instance;
static VkPhysicalDevice gpu;
static VkDevice device;
static VkQueue queues[3];
static uint32_t queue_count;
static VkCommandPool pool;
static VkPhysicalDeviceMemoryProperties memory;
static VkBuffer staging;
static uint8_t *staging_data;
static int spoofed;

#define DEVICE_FUNCTIONS(X) \
    X(vkCreateImage) X(vkGetImageMemoryRequirements) X(vkAllocateMemory) X(vkBindImageMemory) \
    X(vkCreateBuffer) X(vkGetBufferMemoryRequirements) X(vkBindBufferMemory) X(vkMapMemory) \
    X(vkCmdCopyBufferToImage) X(vkCmdCopyImageToBuffer) X(vkCmdClearColorImage) X(vkCmdPushConstants) \
    X(vkBeginCommandBuffer) X(vkEndCommandBuffer) X(vkQueueSubmit) X(vkQueueWaitIdle) \
    X(vkAllocateCommandBuffers) X(vkResetCommandBuffer) X(vkGetDeviceQueue) X(vkCreateCommandPool) \
    X(vkCreateSemaphore) X(vkWaitSemaphores)
#define DECLARE(name) static PFN_##name name;
DEVICE_FUNCTIONS(DECLARE)

typedef struct { VkImage image; uint32_t w, h; } Image;

static void on_timeout(int signal_number)
{
    (void)signal_number;
    printf("kk-metalfx-fi: FAIL: nothing finished within 60 seconds\n");
    _exit(1);
}

static uint32_t memory_type(uint32_t bits, VkMemoryPropertyFlags want)
{
    for (uint32_t i = 0; i < memory.memoryTypeCount; i++)
        if ((bits & (1u << i)) && (memory.memoryTypes[i].propertyFlags & want) == want) return i;
    FAIL("no memory type for %x", want);
}

static Image make_image(VkFormat format, uint32_t w, uint32_t h, VkImageUsageFlags usage)
{
    VkImageCreateInfo info = {
        .sType = VK_STRUCTURE_TYPE_IMAGE_CREATE_INFO, .imageType = VK_IMAGE_TYPE_2D, .format = format,
        .extent = {w, h, 1}, .mipLevels = 1, .arrayLayers = 1, .samples = VK_SAMPLE_COUNT_1_BIT,
        .tiling = VK_IMAGE_TILING_OPTIMAL,
        .usage = usage | VK_IMAGE_USAGE_TRANSFER_SRC_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT | VK_IMAGE_USAGE_SAMPLED_BIT,
    };
    Image image = {.w = w, .h = h};
    CHECK(vkCreateImage(device, &info, NULL, &image.image));
    VkMemoryRequirements need;
    vkGetImageMemoryRequirements(device, image.image, &need);
    VkMemoryAllocateInfo alloc = {
        .sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
        .memoryTypeIndex = memory_type(need.memoryTypeBits, VK_MEMORY_PROPERTY_DEVICE_LOCAL_BIT),
    };
    VkDeviceMemory mem;
    CHECK(vkAllocateMemory(device, &alloc, NULL, &mem));
    CHECK(vkBindImageMemory(device, image.image, mem, 0));
    return image;
}

static VkBuffer make_host_buffer(VkDeviceSize size, uint8_t **data)
{
    VkBufferCreateInfo bci = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = size,
                              .usage = VK_BUFFER_USAGE_TRANSFER_SRC_BIT | VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    VkBuffer buffer;
    CHECK(vkCreateBuffer(device, &bci, NULL, &buffer));
    VkMemoryRequirements need;
    vkGetBufferMemoryRequirements(device, buffer, &need);
    VkMemoryAllocateInfo alloc = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size,
                                  .memoryTypeIndex = memory_type(need.memoryTypeBits, VK_MEMORY_PROPERTY_HOST_VISIBLE_BIT | VK_MEMORY_PROPERTY_HOST_COHERENT_BIT)};
    VkDeviceMemory mem;
    CHECK(vkAllocateMemory(device, &alloc, NULL, &mem));
    CHECK(vkBindBufferMemory(device, buffer, mem, 0));
    CHECK(vkMapMemory(device, mem, 0, VK_WHOLE_SIZE, 0, (void **)data));
    return buffer;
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

static void submit_on(VkQueue queue, VkCommandBuffer cmd, VkSemaphore wait, uint64_t wait_value, VkSemaphore signal, uint64_t signal_value)
{
    VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
    VkTimelineSemaphoreSubmitInfo timeline = {
        .sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
        .waitSemaphoreValueCount = wait ? 1 : 0, .pWaitSemaphoreValues = &wait_value,
        .signalSemaphoreValueCount = signal ? 1 : 0, .pSignalSemaphoreValues = &signal_value,
    };
    VkSubmitInfo submit = {
        .sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &timeline, .commandBufferCount = 1, .pCommandBuffers = &cmd,
        .waitSemaphoreCount = wait ? 1 : 0, .pWaitSemaphores = &wait, .pWaitDstStageMask = &stage,
        .signalSemaphoreCount = signal ? 1 : 0, .pSignalSemaphores = &signal,
    };
    CHECK(vkQueueSubmit(queue, 1, &submit, VK_NULL_HANDLE));
}

static void end_submit_wait(VkCommandBuffer cmd)
{
    CHECK(vkEndCommandBuffer(cmd));
    submit_on(queues[0], cmd, VK_NULL_HANDLE, 0, VK_NULL_HANDLE, 0);
    CHECK(vkQueueWaitIdle(queues[0]));
}

static VkBufferImageCopy copy_region(const Image *image, VkImageAspectFlags aspect, VkDeviceSize offset)
{
    return (VkBufferImageCopy){.bufferOffset = offset, .imageSubresource = {aspect, 0, 0, 1}, .imageExtent = {image->w, image->h, 1}};
}

static void upload(const Image *image, const void *data, size_t size, VkImageAspectFlags aspect)
{
    VkCommandBuffer cmd = new_command_buffer();
    VkBufferImageCopy region = copy_region(image, aspect, 0);
    memcpy(staging_data, data, size);
    begin(cmd);
    vkCmdCopyBufferToImage(cmd, staging, image->image, VK_IMAGE_LAYOUT_GENERAL, 1, &region);
    end_submit_wait(cmd);
}

static const uint8_t *readback(const Image *image)
{
    VkCommandBuffer cmd = new_command_buffer();
    VkBufferImageCopy region = copy_region(image, VK_IMAGE_ASPECT_COLOR_BIT, 0);
    memset(staging_data, 0xCD, (size_t)image->w * image->h * 4);
    begin(cmd);
    vkCmdCopyImageToBuffer(cmd, image->image, VK_IMAGE_LAYOUT_GENERAL, staging, 1, &region);
    end_submit_wait(cmd);
    return staging_data;
}

/* Dark grey with a white square of `side` pixels at x0, vertically centred. */
static void draw(uint8_t *p, uint32_t w, uint32_t h, uint32_t x0, uint32_t side, uint8_t dark)
{
    for (uint32_t y = 0; y < h; y++)
        for (uint32_t x = 0; x < w; x++) {
            int inside = x >= x0 && x < x0 + side && y >= h / 2 - side / 2 && y < h / 2 + side / 2;
            uint8_t *q = p + ((size_t)y * w + x) * 4;
            q[0] = q[1] = q[2] = inside ? 255 : dark;
            q[3] = 255;
        }
}

/* Where the square of `draw` at x0 is in a motion texture of w by h texels over an output of out_w pixels:
 * every texel inside it holds `vx`, every other texel none. */
static void fill_motion(uint16_t *p, uint32_t w, uint32_t h, uint32_t out_w, uint32_t x0, uint32_t side, float vx)
{
    _Float16 half = (_Float16)vx;
    uint16_t bits;
    memcpy(&bits, &half, sizeof(bits));
    memset(p, 0, (size_t)w * h * 4);
    for (uint32_t y = 0; y < h; y++)
        for (uint32_t x = 0; x < w; x++) {
            double ox = (x + 0.5) * out_w / w, oy = (y + 0.5) * out_w / h;
            if (ox >= x0 && ox < x0 + side && oy >= out_w / 2.0 - side / 2.0 && oy < out_w / 2.0 + side / 2.0) p[((size_t)y * w + x) * 2] = bits;
        }
}

static void fill_depth(float *p, uint32_t w, uint32_t h)
{
    for (size_t i = 0; i < (size_t)w * h; i++) p[i] = 0.5f;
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

static int same_pixels(const uint8_t *a, const uint8_t *b, size_t bytes)
{
    return memcmp(a, b, bytes) == 0;
}

static void expect_span(const char *what, const uint8_t *out, uint32_t w, uint32_t h, int first, int last, int slack)
{
    int got_first, got_last;
    bright_span(out, w, h, &got_first, &got_last);
    printf("%s: the square comes out at %d..%d (expected %d..%d)\n", what, got_first, got_last, first, last);
    if (abs(got_first - first) > slack || abs(got_last - last) > slack) FAIL("%s: the square is in the wrong place", what);
}

typedef struct { Image color, depth, motion, output; } Frame;

/* Depth and motion at `in` by `in`, colour and output at SIZE by SIZE. */
static Frame make_frame(uint32_t in, VkImageUsageFlags output_usage)
{
    return (Frame){
        .color = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT),
        .depth = make_image(VK_FORMAT_D32_SFLOAT_S8_UINT, in, in, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT),
        .motion = make_image(VK_FORMAT_R16G16_SFLOAT, in, in, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT),
        .output = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, output_usage),
    };
}

static void upload_depth(const Image *depth)
{
    float *depths = malloc((size_t)depth->w * depth->h * 4);
    fill_depth(depths, depth->w, depth->h);
    upload(depth, depths, (size_t)depth->w * depth->h * 4, VK_IMAGE_ASPECT_DEPTH_BIT);
    free(depths);
}

static Request request(const Frame *f, uint64_t feature, uint32_t flags, float motion_scale)
{
    return (Request){
        .size = sizeof(Request), .operation = INTERPOLATE, .flags = flags, .feature = feature,
        .color = (uint64_t)f->color.image, .depth = (uint64_t)f->depth.image, .motion = (uint64_t)f->motion.image,
        .output = (uint64_t)f->output.image, .input_width = f->depth.w, .input_height = f->depth.h,
        .motion_scale_x = motion_scale, .motion_scale_y = motion_scale,
        .delta_time = 1.0f / 60.0f, .near_plane = 0.1f, .far_plane = 100.0f, .field_of_view = 60.0f, .aspect_ratio = 1.0f,
        .mvec_width = f->depth.w, .mvec_height = f->depth.h,
    };
}

static void record(VkCommandBuffer cmd, const Request *rq)
{
    vkCmdPushConstants(cmd, VK_NULL_HANDLE, METALFX_MAGIC, 0, sizeof(*rq), rq);
}

static void interpolate_now(const Request *rq)
{
    VkCommandBuffer cmd = new_command_buffer();
    begin(cmd);
    record(cmd, rq);
    end_submit_wait(cmd);
}

/* The square moves 16 pixels to the right each frame, and each frame is handed over with the motion
 * that tells where its pixels were in the last one. The frame between the last two has the square
 * 8 pixels left of where it is now. Returns how many of frames 2 to 4 have it there. */
static int moving_square(const char *what, const Frame *f, float motion_scale, float motion_texels_per_pixel, uint64_t feature)
{
    uint8_t *pixels = malloc((size_t)SIZE * SIZE * 4);
    uint16_t *vectors = malloc((size_t)f->motion.w * f->motion.h * 4);
    int good = 0;
    for (uint32_t frame = 0; frame < 5; frame++) {
        uint32_t x0 = 40 + 16 * frame;
        draw(pixels, SIZE, SIZE, x0, 64, 20);
        fill_motion(vectors, f->motion.w, f->motion.h, SIZE, x0, 64, -16.0f * motion_texels_per_pixel);
        upload(&f->color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        upload(&f->motion, vectors, (size_t)f->motion.w * f->motion.h * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        Request rq = request(f, feature, frame == 0 ? RESET_HISTORY : 0, motion_scale);
        interpolate_now(&rq);
        const uint8_t *out = readback(&f->output);
        int first, last;
        bright_span(out, SIZE, SIZE, &first, &last);
        printf("%s, frame %u: the square is at %u (was at %u), the frame between has it at %d..%d\n", what, frame, x0, x0 - 16, first, last);
        if (frame == 0 && first != (int)x0) FAIL("%s: the first frame (a reset) should be a copy of the colour", what);
        if (frame >= 2 && abs(first - ((int)x0 - 8)) <= 2 && abs(last - ((int)x0 - 8 + 63)) <= 2) good++;
    }
    free(pixels);
    free(vectors);
    return good;
}

/* A HUD that stays where it is while the scene moves, drawn into the colour as a finished frame
 * has it (DLSS frame generation is given the back buffer, UI included). The interpolated frame must
 * show the square between its last two positions and the HUD unmoved and whole. */
#define HUD_X0 16
#define HUD_Y0 8
#define HUD_W 64
#define HUD_H 16

static void draw_hud(uint8_t *p)
{
    for (uint32_t y = HUD_Y0; y < HUD_Y0 + HUD_H; y++)
        for (uint32_t x = HUD_X0; x < HUD_X0 + HUD_W; x++) {
            uint8_t *q = p + ((size_t)y * SIZE + x) * 4;
            q[0] = 0, q[1] = 0, q[2] = 255, q[3] = 255;
        }
}

static uint32_t hud_pixels(const uint8_t *out)
{
    uint32_t n = 0;
    for (uint32_t y = HUD_Y0; y < HUD_Y0 + HUD_H; y++)
        for (uint32_t x = HUD_X0; x < HUD_X0 + HUD_W; x++) {
            const uint8_t *q = out + ((size_t)y * SIZE + x) * 4;
            n += q[2] > 240 && q[0] < 16 && q[1] < 16;
        }
    return n;
}


static void fill_pan_motion(uint16_t *p, uint32_t w, uint32_t h)
{
    /* The scene moves left, so a pixel's source in the last frame is 16 to the right. */
    _Float16 half = (_Float16)16.0f;
    uint16_t bits;
    memcpy(&bits, &half, sizeof(bits));
    memset(p, 0, (size_t)w * h * 4);
    for (size_t i = 0; i < (size_t)w * h; i++) p[i * 2] = bits;
}

/* A textured scene that pans 16 pixels per frame under a HUD that stays put: a red bar and a half
 * transparent dark panel with light stripes. The background has detail at every scale, so a frame that
 * is not warped to the midpoint, or a second copy of the scene laid over it, shows up as an error. */
#define PANEL_X0 150
#define PANEL_Y0 180
#define PANEL_W 96
#define PANEL_H 48
#define MARGIN 24

static uint8_t texel(uint32_t x, uint32_t y)
{
    uint32_t h = (x / 3) * 73856093u ^ (y / 3) * 19349663u;
    h ^= h >> 13;
    h *= 0x5bd1e995u;
    h ^= h >> 15;
    return (uint8_t)(40 + (h & 0x3f) + ((x * 7 + y * 3) & 0x3f));
}

static void draw_world(uint8_t *p, uint32_t shift)
{
    for (uint32_t y = 0; y < SIZE; y++)
        for (uint32_t x = 0; x < SIZE; x++) {
            uint8_t *q = p + ((size_t)y * SIZE + x) * 4;
            uint8_t g = texel(x + shift, y);
            q[0] = g; q[1] = (uint8_t)(g / 2 + 30); q[2] = (uint8_t)(255 - g); q[3] = 255;
        }
}

#define BAR_X0 100
#define BAR_Y0 40

static int in_bar(uint32_t x, uint32_t y)
{
    return x >= BAR_X0 && x < BAR_X0 + HUD_W && y >= BAR_Y0 && y < BAR_Y0 + HUD_H;
}

static int in_panel(uint32_t x, uint32_t y)
{
    return x >= PANEL_X0 && x < PANEL_X0 + PANEL_W && y >= PANEL_Y0 && y < PANEL_Y0 + PANEL_H;
}

/* The finished frame: the world with the HUD over it. */
static void draw_with_hud(uint8_t *p)
{
    for (uint32_t y = 0; y < SIZE; y++)
        for (uint32_t x = 0; x < SIZE; x++) {
            uint8_t *q = p + ((size_t)y * SIZE + x) * 4;
            if (in_bar(x, y)) {
                q[0] = 0; q[1] = 0; q[2] = 255;
            } else if (in_panel(x, y)) {
                int stripe = ((x - PANEL_X0) / 4) % 2 == 0 && (y - PANEL_Y0) % 12 < 4;
                for (int c = 0; c < 3; c++) q[c] = stripe ? 230 : (uint8_t)(q[c] / 2);
            }
        }
}

typedef struct { double background, bar, panel; uint32_t bar_exact; } Stats;

static Stats difference_stats(const uint8_t *out, const uint8_t *truth)
{
    double sum[3] = {0, 0, 0};
    uint32_t n[3] = {0, 0, 0}, bar_exact = 0;
    for (uint32_t y = MARGIN; y < SIZE - MARGIN; y++)
        for (uint32_t x = MARGIN; x < SIZE - MARGIN; x++) {
            const uint8_t *a = out + ((size_t)y * SIZE + x) * 4, *b = truth + ((size_t)y * SIZE + x) * 4;
            double d = (abs(a[0] - b[0]) + abs(a[1] - b[1]) + abs(a[2] - b[2])) / 3.0;
            int region = in_bar(x, y) ? 1 : in_panel(x, y) ? 2 : 0;
            sum[region] += d;
            n[region]++;
            if (region == 1) bar_exact += d < 3.0;
        }
    return (Stats){sum[0] / n[0], sum[1] / n[1], sum[2] / n[2], bar_exact};
}

/* The edge pass (patch 0033) takes a pixel whose source lies outside the frame from a reprojection:
 * the current frame half a vector back, the previous frame half a vector forward, each only where it
 * lies inside the frame. A uniform pan shows what that must give. Every sample is a whole number of
 * pixels away, so the fill equals the world shifted by half the pan, which is the frame at the
 * midpoint. The outermost columns are pure fill, and the middle of the frame is what MetalFX made.
 *
 * A game may darken its frames towards the borders (a vignette), and the pass estimates that shading
 * online with no game-specific constants. Three runs check it with online shading left on:
 *   0: plain world (no vignette) -> estimate must stay ~0, leaving the fill unscaled;
 *   1: exponential border vignette -> recovered online;
 *   2: sine vignette (different shape) -> recovered online;
 *   plus a history reset from a vignetted scene back to a plain world -> clears the estimate. */
#define EDGE_PAN 40

enum { EDGE_PLAIN = 0, EDGE_EXP_VIGNETTE = 1, EDGE_SINE_VIGNETTE = 2 };

static double vignette_gain(int mode, uint32_t x, uint32_t y)
{
    if (mode == EDGE_EXP_VIGNETTE) {
        const double falloff = 300.0 / 1080.0 * SIZE;
        const double ex = fmin(x + 0.5, SIZE - (x + 0.5)), ey = fmin(y + 0.5, SIZE - (y + 0.5));
        return exp(-0.458 * (exp(-ex / falloff) + exp(-ey / falloff)));
    }
    if (mode == EDGE_SINE_VIGNETTE) {
        return 0.60 + 0.40 * sin(M_PI * (x + 0.5) / SIZE);
    }
    return 1.0;
}

static void apply_vignette(int mode, uint8_t *p)
{
    if (mode == EDGE_PLAIN) return;
    for (uint32_t y = 0; y < SIZE; y++)
        for (uint32_t x = 0; x < SIZE; x++)
            for (int c = 0; c < 3; c++) {
                uint8_t *q = p + ((size_t)y * SIZE + x) * 4 + c;
                *q = (uint8_t)lround(*q * vignette_gain(mode, x, y));
            }
}

static void edge_pan(const Frame *f, uint64_t feature, int mode, uint8_t *out_img, uint8_t *cur_img)
{
    uint8_t *world = malloc((size_t)SIZE * SIZE * 4);
    uint16_t *vectors = calloc((size_t)f->motion.w * f->motion.h, 4);
    _Float16 half = (_Float16)EDGE_PAN;
    for (size_t i = 0; i < (size_t)f->motion.w * f->motion.h; i++) memcpy(&vectors[i * 2], &half, 2);
    upload(&f->motion, vectors, (size_t)f->motion.w * f->motion.h * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    for (uint32_t frame = 0; frame < 4; frame++) {
        draw_world(world, 40 + EDGE_PAN * frame);
        apply_vignette(mode, world);
        upload(&f->color, world, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        Request rq = request(f, feature, frame == 0 ? RESET_HISTORY : 0, 1.0f);
        interpolate_now(&rq);
    }
    memcpy(cur_img, world, (size_t)SIZE * SIZE * 4);
    memcpy(out_img, readback(&f->output), (size_t)SIZE * SIZE * 4);
    free(world); free(vectors);
}

static void edge_pass(int mode)
{
    const uint32_t tolerance = mode == EDGE_PLAIN ? 2 : mode == EDGE_EXP_VIGNETTE ? 3 : 4;
    const char *label = mode == EDGE_PLAIN ? "" : mode == EDGE_EXP_VIGNETTE ? " under an exponential vignette" : " under a sine vignette";
    /* The pass runs over 1.50 vectors and feathers over 64 pixels: 60 + 64 from each edge. */
    const uint32_t outer = EDGE_PAN / 2, middle_from = 124;
    Frame f = make_frame(SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_STORAGE_BIT);
    upload_depth(&f.depth);
    uint8_t *on = malloc((size_t)SIZE * SIZE * 4), *off = malloc((size_t)SIZE * SIZE * 4);
    uint8_t *cur = malloc((size_t)SIZE * SIZE * 4), *midpoint = malloc((size_t)SIZE * SIZE * 4);
    unsetenv("LMISXH_AKMOCL_KK_FI_EDGE_VIGNETTE");
    setenv("LMISXH_AKMOCL_KK_FI_EDGE_FIX", "0", 1);
    edge_pan(&f, 300 + (uint64_t)mode * 2, mode, off, cur);
    unsetenv("LMISXH_AKMOCL_KK_FI_EDGE_FIX");
    edge_pan(&f, 301 + (uint64_t)mode * 2, mode, on, cur);
    draw_world(midpoint, 40 + EDGE_PAN * 3 - EDGE_PAN / 2);
    apply_vignette(mode, midpoint);
    uint32_t edge_bad = 0, edge_n = 0, mid_bad = 0, mid_n = 0;
    for (uint32_t y = MARGIN; y < SIZE - MARGIN; y++)
        for (uint32_t x = 0; x < SIZE; x++) {
            const size_t i = ((size_t)y * SIZE + x) * 4;
            const bool edge = x < outer || x >= SIZE - outer, middle = x >= middle_from && x < SIZE - middle_from;
            for (int c = 0; c < 3; c++) {
                if (edge) edge_n++, edge_bad += abs(on[i + c] - midpoint[i + c]) > tolerance;
                if (middle) mid_n++, mid_bad += abs(on[i + c] - off[i + c]) > tolerance;
            }
        }
    printf("edge pass%s: %u of %u values in the outer %u columns are the world at the midpoint, %u of %u in the middle are as MetalFX made them\n",
           label, edge_n - edge_bad, edge_n, outer, mid_n - mid_bad, mid_n);
    if (edge_bad || mid_bad) FAIL("edge pass%s: the outer columns or the middle are wrong", label);

    if (mode == EDGE_EXP_VIGNETTE) {
        /* A history reset on the same feature must clear the learned shading so a plain scene stays unscaled. */
        edge_pan(&f, 301 + (uint64_t)mode * 2, EDGE_PLAIN, on, cur);
        draw_world(midpoint, 40 + EDGE_PAN * 3 - EDGE_PAN / 2);
        uint32_t reset_bad = 0, reset_n = 0;
        for (uint32_t y = MARGIN; y < SIZE - MARGIN; y++)
            for (uint32_t x = 0; x < SIZE; x++)
                if (x < outer || x >= SIZE - outer) {
                    const size_t i = ((size_t)y * SIZE + x) * 4;
                    for (int c = 0; c < 3; c++) reset_n++, reset_bad += abs(on[i + c] - midpoint[i + c]) > 2;
                }
        printf("edge pass after reset to plain: %u of %u values in the outer %u columns are the unscaled midpoint\n",
               reset_n - reset_bad, reset_n, outer);
        if (reset_bad) FAIL("edge pass after reset: stale shading carried over");
    }
    free(on); free(off); free(cur); free(midpoint);
}

/* What Streamline gives frame generation: the world without the HUD as the colour, the finished frame as
 * the composited UI texture. The frame between must be the world at the midpoint of the pan with the HUD
 * where it is in both real frames. */
static void hud_over_texture(const Frame *f)
{
    uint8_t *world = malloc((size_t)SIZE * SIZE * 4), *with_hud = malloc((size_t)SIZE * SIZE * 4);
    uint8_t *truth = malloc((size_t)SIZE * SIZE * 4);
    uint16_t *vectors = malloc((size_t)f->motion.w * f->motion.h * 4);
    Image backbuffer = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    Image hudless = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    fill_pan_motion(vectors, f->motion.w, f->motion.h);
    upload(&f->motion, vectors, (size_t)f->motion.w * f->motion.h * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    for (uint32_t frame = 0; frame < 4; frame++) {
        draw_world(world, 40 + 16 * frame);
        memcpy(with_hud, world, (size_t)SIZE * SIZE * 4);
        draw_with_hud(with_hud);
        upload(&backbuffer, with_hud, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        upload(&hudless, world, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        Request rq = request(f, 140, frame == 0 ? RESET_HISTORY : 0, 1.0f);
        rq.color = (uint64_t)hudless.image;
        rq.ui = (uint64_t)backbuffer.image;
        rq.flags |= UI_COMPOSITED;
        interpolate_now(&rq);
        if (frame == 3) {
            draw_world(truth, 40 + 16 * 3 - 8);
            draw_with_hud(truth);
            Stats s = difference_stats(readback(&f->output), truth);
            printf("HUD over texture: background error %.2f, bar error %.2f (%u of %u exact), panel error %.2f\n", s.background, s.bar, s.bar_exact, HUD_W * HUD_H, s.panel);
            if (s.background > 4.0) FAIL("HUD over texture: the background is not the midpoint of the pan (a copy of the finished frame is laid over it)");
            if (s.bar_exact < HUD_W * HUD_H * 95 / 100) FAIL("HUD over texture: the HUD bar is warped, smeared or washed out");
        }
    }
    free(world); free(with_hud); free(truth); free(vectors);
}

static void hud_fixed(const Frame *f)
{
    uint8_t *pixels = malloc((size_t)SIZE * SIZE * 4);
    uint16_t *vectors = malloc((size_t)f->motion.w * f->motion.h * 4);
    for (uint32_t frame = 0; frame < 5; frame++) {
        uint32_t x0 = 40 + 16 * frame;
        draw(pixels, SIZE, SIZE, x0, 64, 20);
        draw_hud(pixels);
        fill_motion(vectors, f->motion.w, f->motion.h, SIZE, x0, 64, -16.0f);
        upload(&f->color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        upload(&f->motion, vectors, (size_t)f->motion.w * f->motion.h * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        Request rq = request(f, 5, frame == 0 ? RESET_HISTORY : 0, 1.0f);
        interpolate_now(&rq);
        if (frame < 2) continue;
        const uint8_t *out = readback(&f->output);
        uint32_t hud = hud_pixels(out);
        printf("HUD fixed, frame %u: %u of %u HUD pixels intact in the frame between\n", frame, hud, HUD_W * HUD_H);
        expect_span("HUD fixed", out, SIZE, SIZE, (int)x0 - 8, (int)x0 - 8 + 63, 2);
        if (hud < HUD_W * HUD_H * 95 / 100) FAIL("HUD fixed: the HUD is smeared or dropped in the frame between");
    }
    free(pixels);
    free(vectors);
}

static void open_device(const char *driver)
{
    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("%s did not load: %s", driver, dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-metalfx-fi",
                             .pEngineName = "none", .apiVersion = VK_API_VERSION_1_2};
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
    printf("gpu: %s, vendor %04x, driverInfo \"%s\"\n", props.properties.deviceName, props.properties.vendorID, driver_props.driverInfo);

    /* The request is taken only where the prefix has made the driver an NVIDIA adapter, and the driver says so. */
    const char *vendor = getenv("LMISXH_AKMOCL_KK_GPU_VENDOR_ID");
    spoofed = vendor && strtoul(vendor, NULL, 16) == 0x10de;
    int has_scaler = strstr(driver_props.driverInfo, SCALER_MARKER) != NULL;
    int has_interpolator = strstr(driver_props.driverInfo, INTERPOLATOR_MARKER) != NULL;
    printf("spoof %s: driverInfo %s the frame interpolation marker\n", spoofed ? "on" : "off", has_interpolator ? "has" : "lacks");
    if (has_interpolator != spoofed) FAIL("the frame interpolation marker should be %s", spoofed ? "there" : "absent");
    if (spoofed && !has_scaler) FAIL("the temporal scaler marker is missing too");

    memory_properties(gpu, &memory);
    uint32_t count = 16;
    VkQueueFamilyProperties family_props[16];
    families(gpu, &count, family_props);
    queue_count = spoofed ? 3 : 1;
    if (family_props[0].queueCount < queue_count) FAIL("family 0 has only %u queue(s)", family_props[0].queueCount);
    float priorities[3] = {1.0f, 1.0f, 1.0f};
    VkDeviceQueueCreateInfo qci = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueFamilyIndex = 0, .queueCount = queue_count, .pQueuePriorities = priorities};
    VkPhysicalDeviceVulkan12Features features12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, .timelineSemaphore = VK_TRUE};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &features12, .queueCreateInfoCount = 1, .pQueueCreateInfos = &qci};
    CHECK(create_device(gpu, &dci, NULL, &device));
#define LOAD(name) name = (PFN_##name)device_proc(device, #name); if (!name) FAIL("no " #name);
    DEVICE_FUNCTIONS(LOAD)
    for (uint32_t i = 0; i < queue_count; i++) vkGetDeviceQueue(device, 0, i, &queues[i]);
    VkCommandPoolCreateInfo cpi = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
                                   .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT, .queueFamilyIndex = 0};
    CHECK(vkCreateCommandPool(device, &cpi, NULL, &pool));
    staging = make_host_buffer(SIZE * SIZE * 4, &staging_data);
}

static VkSemaphore new_timeline(void)
{
    VkSemaphoreTypeCreateInfo type = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO, .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
    VkSemaphoreCreateInfo info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &type};
    VkSemaphore semaphore;
    CHECK(vkCreateSemaphore(device, &info, NULL, &semaphore));
    return semaphore;
}

/* Streamline's shape: the game draws on queue 0 and signals, the interpolation is recorded on queue 2
 * after that wait and signals, and queue 1 (the present queue) copies the result after that. Every
 * second frame is submitted consumers first. */
static void cross_queue(void)
{
    enum { PIXELS = SIZE * SIZE * 4 };
    uint8_t *upload_data, *readback_data;
    VkBuffer upload_buffer = make_host_buffer((VkDeviceSize)FRAMES * 3 * PIXELS, &upload_data);
    VkBuffer readback_buffer = make_host_buffer((VkDeviceSize)FRAMES * PIXELS, &readback_data);
    Frame frames[FRAMES];
    VkSemaphore produced = new_timeline(), interpolated = new_timeline(), copied = new_timeline();
    uint8_t *pixels = malloc(PIXELS);
    uint16_t *vectors = malloc(PIXELS);
    VkCommandBuffer produce[FRAMES], interpolate[FRAMES], copy_out[FRAMES];

    for (uint32_t k = 0; k < FRAMES; k++) {
        frames[k] = make_frame(SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
        uint32_t x0 = 16 + 6 * k;
        uint8_t *slice = upload_data + (size_t)k * 3 * PIXELS;
        draw(pixels, SIZE, SIZE, x0, 64, 20);
        memcpy(slice, pixels, PIXELS);
        fill_depth((float *)(slice + PIXELS), SIZE, SIZE);
        fill_motion(vectors, SIZE, SIZE, SIZE, x0, 64, -6.0f);
        memcpy(slice + 2 * PIXELS, vectors, PIXELS);

        produce[k] = new_command_buffer();
        VkBufferImageCopy colour = copy_region(&frames[k].color, VK_IMAGE_ASPECT_COLOR_BIT, (VkDeviceSize)k * 3 * PIXELS);
        VkBufferImageCopy depth = copy_region(&frames[k].depth, VK_IMAGE_ASPECT_DEPTH_BIT, (VkDeviceSize)k * 3 * PIXELS + PIXELS);
        VkBufferImageCopy motion = copy_region(&frames[k].motion, VK_IMAGE_ASPECT_COLOR_BIT, (VkDeviceSize)k * 3 * PIXELS + 2 * PIXELS);
        begin(produce[k]);
        vkCmdCopyBufferToImage(produce[k], upload_buffer, frames[k].color.image, VK_IMAGE_LAYOUT_GENERAL, 1, &colour);
        vkCmdCopyBufferToImage(produce[k], upload_buffer, frames[k].depth.image, VK_IMAGE_LAYOUT_GENERAL, 1, &depth);
        vkCmdCopyBufferToImage(produce[k], upload_buffer, frames[k].motion.image, VK_IMAGE_LAYOUT_GENERAL, 1, &motion);
        CHECK(vkEndCommandBuffer(produce[k]));

        interpolate[k] = new_command_buffer();
        Request rq = request(&frames[k], 40, k == 0 ? RESET_HISTORY : 0, 1.0f);
        begin(interpolate[k]);
        record(interpolate[k], &rq);
        CHECK(vkEndCommandBuffer(interpolate[k]));

        copy_out[k] = new_command_buffer();
        VkBufferImageCopy result = copy_region(&frames[k].output, VK_IMAGE_ASPECT_COLOR_BIT, (VkDeviceSize)k * PIXELS);
        begin(copy_out[k]);
        vkCmdCopyImageToBuffer(copy_out[k], frames[k].output.image, VK_IMAGE_LAYOUT_GENERAL, readback_buffer, 1, &result);
        CHECK(vkEndCommandBuffer(copy_out[k]));
    }
    memset(readback_data, 0xCD, (size_t)FRAMES * PIXELS);

    for (uint32_t k = 0; k < FRAMES; k++) {
        if (k % 2) {
            submit_on(queues[1], copy_out[k], interpolated, k + 1, copied, k + 1);
            submit_on(queues[2], interpolate[k], produced, k + 1, interpolated, k + 1);
            submit_on(queues[0], produce[k], VK_NULL_HANDLE, 0, produced, k + 1);
        } else {
            submit_on(queues[0], produce[k], VK_NULL_HANDLE, 0, produced, k + 1);
            submit_on(queues[2], interpolate[k], produced, k + 1, interpolated, k + 1);
            submit_on(queues[1], copy_out[k], interpolated, k + 1, copied, k + 1);
        }
    }
    uint64_t last = FRAMES;
    VkSemaphoreWaitInfo wait = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1, .pSemaphores = &copied, .pValues = &last};
    CHECK(vkWaitSemaphores(device, &wait, 20ull * 1000000000ull));

    /* From the third frame on the frame between has the square 1 to 5 pixels left of where it is
     * (its edges are blurred, so only the middle is exact enough to tell from a neighbouring frame). */
    int correct = 0;
    for (uint32_t k = 2; k < FRAMES; k++) {
        uint32_t x0 = 16 + 6 * k;
        int first, last_x;
        bright_span(readback_data + (size_t)k * PIXELS, SIZE, SIZE, &first, &last_x);
        double offset = (first + last_x) / 2.0 - (x0 + 31.5);
        if (first >= 0 && offset <= -0.5 && offset >= -5.5) correct++;
        else printf("cross-queue frame %u: the square comes out at %d..%d (the colour has it at %u..%u)\n", k, first, last_x, x0, x0 + 63);
    }
    printf("cross-queue: %d of %d frames have the square between its last two positions\n", correct, FRAMES - 2);
    if (correct != FRAMES - 2) FAIL("cross-queue: some frames are wrong");
    free(pixels);
    free(vectors);
}

int main(void)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to the path of libvulkan_kosmickrisp.dylib");
    signal(SIGALRM, on_timeout);
    alarm(60);
    open_device(driver);
    uint8_t *pixels = malloc((size_t)SIZE * SIZE * 4);

    if (!spoofed) {
        /* Without the variable the driver does not take the request: the output stays as it was. */
        Frame f = make_frame(SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
        draw(pixels, SIZE, SIZE, 100, 64, 20);
        upload(&f.color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        uint8_t *blank = calloc((size_t)SIZE * SIZE, 4);
        upload(&f.output, blank, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        upload_depth(&f.depth);
        Request rq = request(&f, 1, RESET_HISTORY, 1.0f);
        interpolate_now(&rq);
        if (!same_pixels(readback(&f.output), blank, (size_t)SIZE * SIZE * 4)) FAIL("the driver took the request without the spoof");
        printf("without the spoof: the request leaves the output untouched\n");
        printf("kk-metalfx-fi: ok\n");
        return 0;
    }

    /* 1. Depth and motion at the size of the colour, motion in pixels with a scale of 1. */
    Frame full = make_frame(SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_STORAGE_BIT);
    upload_depth(&full.depth);
    if (moving_square("full size", &full, 1.0f, 1.0f, 1) < 3) FAIL("full size: frames 2 to 4 should show the square between its last two positions");

    hud_over_texture(&full);
    /* 1b. A fixed HUD in the colour. */
    hud_fixed(&full);

    edge_pass(EDGE_PLAIN);
    edge_pass(EDGE_EXP_VIGNETTE);
    edge_pass(EDGE_SINE_VIGNETTE);

    /* 2. Depth and motion at 148 by 148, as a render size below the output. Motion is in units of the
     * output width (a pixel is 1/256), and the request carries the scale in pixels per unit, as
     * Streamline's MvecScale does (the game's scale times the vectors' width). A scale that is far too
     * large, as nvngx.dll once sent, shrinks the interpolated square to a few pixels. */
    Frame low = make_frame(SMALL, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    upload_depth(&low.depth);
    if (moving_square("render size", &low, (float)SMALL, 1.0f / SIZE, 2) < 3) FAIL("render size: frames 2 to 4 should show the square between its last two positions");

    /* 3. An output image that lacks what MetalFX writes to (shared storage, no usage beyond transfer):
     * the result still arrives. */
    Frame plain = make_frame(SIZE, 0);
    upload_depth(&plain.depth);
    uint16_t *vectors = malloc((size_t)SIZE * SIZE * 4);
    for (uint32_t frame = 0; frame < 3; frame++) {
        uint32_t x0 = 40 + 16 * frame;
        draw(pixels, SIZE, SIZE, x0, 64, 20);
        fill_motion(vectors, SIZE, SIZE, SIZE, x0, 64, -16.0f);
        upload(&plain.color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        upload(&plain.motion, vectors, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
        Request rq = request(&plain, 4, frame == 0 ? RESET_HISTORY : 0, 1.0f);
        rq.ui = (uint64_t)plain.color.image;
        rq.flags |= UI_COMPOSITED;
        interpolate_now(&rq);
        if (frame == 2) expect_span("plain output with a UI texture", readback(&plain.output), SIZE, SIZE, (int)x0 - 8, (int)x0 - 8 + 63, 2);
    }

    /* 4. The program does not want an interpolated frame: the output is the colour and the real frame
     * goes to OutputReal from the backbuffer (a different picture from the HUD-less colour). Then a
     * reset on a new scene leaves nothing of the old one. */
    Image real = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    Image backbuffer = make_image(VK_FORMAT_B8G8R8A8_UNORM, SIZE, SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    uint8_t *with_hud = malloc((size_t)SIZE * SIZE * 4);
    draw(with_hud, SIZE, SIZE, 150, 64, 90);
    upload(&backbuffer, with_hud, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    draw(pixels, SIZE, SIZE, 90, 64, 20);
    upload(&plain.color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    Request copy = request(&plain, 4, COPY_ONLY, 1.0f);
    copy.output_real = (uint64_t)real.image;
    copy.backbuffer = (uint64_t)backbuffer.image;
    interpolate_now(&copy);
    if (!same_pixels(readback(&plain.output), pixels, (size_t)SIZE * SIZE * 4)) FAIL("copy only: the output should be the colour");
    if (!same_pixels(readback(&real), with_hud, (size_t)SIZE * SIZE * 4)) FAIL("copy only: OutputReal should be the backbuffer");
    printf("copy only: the output is the colour and OutputReal is the backbuffer\n");
    memset(vectors, 0, (size_t)SIZE * SIZE * 4);
    upload(&plain.motion, vectors, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    draw(pixels, SIZE, SIZE, 10, 64, 20);
    upload(&plain.color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    Request scene = request(&plain, 4, RESET_HISTORY, 1.0f);
    interpolate_now(&scene);
    if (!same_pixels(readback(&plain.output), pixels, (size_t)SIZE * SIZE * 4)) FAIL("reset: the output should be the new scene alone");
    printf("reset: no trace of the earlier scene\n");

    /* 5. Streamline's queues. */
    cross_queue();

    /* 6 is the run without the variable (see the top). 7. A release with work in flight, then the
     * same feature again at another size. */
    Frame again = make_frame(SIZE, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT);
    upload_depth(&again.depth);
    draw(pixels, SIZE, SIZE, 60, 64, 20);
    upload(&again.color, pixels, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    memset(vectors, 0, (size_t)SIZE * SIZE * 4);
    upload(&again.motion, vectors, (size_t)SIZE * SIZE * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    VkCommandBuffer first = new_command_buffer(), second = new_command_buffer();
    Request one = request(&again, 7, RESET_HISTORY, 1.0f);
    begin(first);
    record(first, &one);
    CHECK(vkEndCommandBuffer(first));
    submit_on(queues[0], first, VK_NULL_HANDLE, 0, VK_NULL_HANDLE, 0);
    Request release = {.size = sizeof(Request), .operation = RELEASE, .feature = 7};
    Frame other = {
        .color = make_image(VK_FORMAT_B8G8R8A8_UNORM, 128, 128, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT),
        .depth = make_image(VK_FORMAT_D32_SFLOAT_S8_UINT, 128, 128, VK_IMAGE_USAGE_DEPTH_STENCIL_ATTACHMENT_BIT),
        .motion = make_image(VK_FORMAT_R16G16_SFLOAT, 128, 128, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT),
        .output = make_image(VK_FORMAT_B8G8R8A8_UNORM, 128, 128, VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT),
    };
    upload_depth(&other.depth);
    draw(pixels, 128, 128, 30, 32, 20);
    upload(&other.color, pixels, 128 * 128 * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    memset(vectors, 0, 128 * 128 * 4);
    upload(&other.motion, vectors, 128 * 128 * 4, VK_IMAGE_ASPECT_COLOR_BIT);
    Request two = request(&other, 7, RESET_HISTORY, 1.0f);
    two.input_width = two.input_height = two.mvec_width = two.mvec_height = 128;
    begin(second);
    record(second, &release);
    record(second, &two);
    end_submit_wait(second);
    CHECK(vkQueueWaitIdle(queues[0]));
    draw(pixels, SIZE, SIZE, 60, 64, 20);
    if (!same_pixels(readback(&again.output), pixels, (size_t)SIZE * SIZE * 4)) FAIL("release: the work recorded before the release is wrong");
    draw(pixels, 128, 128, 30, 32, 20);
    if (!same_pixels(readback(&other.output), pixels, 128 * 128 * 4)) FAIL("release: the new effect's first frame should be a copy of the colour");
    printf("release: work in flight finished, and the same feature works again at another size\n");

    printf("kk-metalfx-fi: ok\n");
    return 0;
}
