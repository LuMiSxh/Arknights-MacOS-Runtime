// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of KosmicKrisp patch 0026 (a present gated on work nobody has submitted is not frame latency).
 *
 * Streamline presents twice per frame from a pacer thread that holds a lock while it acquires. The work a
 * queued present waits for is submitted by another thread that needs that lock, so it only runs once the
 * acquire has returned. Patch 0005 bounds the frames in flight and made the acquire wait for those
 * presents. The two waited for each other until a 500 ms timeout broke the cycle, every frame.
 *
 * The program models that. Each frame the pacer acquires, submits a clear that waits for timeline
 * value f, and presents. A second thread signals value f only once the acquire of frame f+2 has returned,
 * or after 500 ms. With the bound counting every present, each acquire stalls for about 500 ms. Counting
 * only presents the GPU can finish keeps every acquire under 300 ms.
 *
 * The queue-order scenario (argument "queue-order", patch 0027) puts the gated submit ahead of the
 * clear on the same queue. The clear waits only for the acquire, so the present looks certain, yet it
 * cannot finish before the gate opens. Without patch 0027 each acquire waits 1000 ms; with it the first
 * stalled acquire ends after 100 ms and later ones are immediate.
 *
 *   cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-frame-latency.m -framework Foundation -framework QuartzCore \
 *      -o "$TMPDIR/kk-frame-latency"
 *   KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-frame-latency" [gated-present|queue-order]
 *
 * Prints "kk-frame-latency: ok" and exits 0 when every acquire stays short.
 */

#define VK_NO_PROTOTYPES
#define VK_USE_PLATFORM_METAL_EXT
#import <QuartzCore/CAMetalLayer.h>
#include <dlfcn.h>
#include <pthread.h>
#include <time.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define FAIL(...) do { printf("kk-frame-latency: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)
#define IMAGES 4
#define FRAMES 12
#define STALL_LIMIT_NS (300ull * 1000000ull)
#define ONE_SECOND_NS 1000000000ull

static PFN_vkGetInstanceProcAddr get_instance_proc;

static uint64_t now_ns(void)
{
    struct timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return (uint64_t)t.tv_sec * ONE_SECOND_NS + (uint64_t)t.tv_nsec;
}

/* Stands for the thread that needs the pacer's lock: it signals timeline value f+1 only after the acquire
 * of frame f+2 has returned, or after 500 ms. */
static struct {
    VkDevice device;
    PFN_vkSignalSemaphore signal;
    VkSemaphore semaphore;
    pthread_mutex_t lock;
    pthread_cond_t changed;
    int acquired;
} gate_signaller;

static void *signal_gate(void *unused)
{
    (void)unused;
    for (int frame = 0; frame < FRAMES; frame++) {
        pthread_mutex_lock(&gate_signaller.lock);
        struct timespec deadline;
        clock_gettime(CLOCK_REALTIME, &deadline);
        deadline.tv_nsec += 500 * 1000000;
        deadline.tv_sec += deadline.tv_nsec / 1000000000;
        deadline.tv_nsec %= 1000000000;
        while (gate_signaller.acquired < frame + 3 &&
               pthread_cond_timedwait(&gate_signaller.changed, &gate_signaller.lock, &deadline) == 0) {}
        pthread_mutex_unlock(&gate_signaller.lock);
        VkSemaphoreSignalInfo info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_SIGNAL_INFO, .semaphore = gate_signaller.semaphore,
                                      .value = (uint64_t)frame + 1};
        gate_signaller.signal(gate_signaller.device, &info);
    }
    return NULL;
}



#define LOAD(var, instance, name) var = (PFN_##name)get_instance_proc(instance, #name); \
    if (!var) FAIL("no " #name)

int main(int argc, char **argv)
{
    const bool queue_order = argc > 1 && strcmp(argv[1], "queue-order") == 0;
    if (argc > 1 && !queue_order && strcmp(argv[1], "gated-present") != 0) FAIL("unknown scenario %s", argv[1]);
    const char *scenario = queue_order ? "queue-order" : "gated-present";
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to the path of libvulkan_kosmickrisp.dylib");
    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("dlopen: %s", dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-frame-latency",
                             .apiVersion = VK_API_VERSION_1_2};
    const char *instance_extensions[] = {VK_KHR_SURFACE_EXTENSION_NAME, VK_EXT_METAL_SURFACE_EXTENSION_NAME};
    VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app,
                                .enabledExtensionCount = 2, .ppEnabledExtensionNames = instance_extensions};
    VkInstance instance;
    CHECK(create_instance(&ici, NULL, &instance));

    PFN_vkEnumeratePhysicalDevices enumerate;
    PFN_vkGetPhysicalDeviceQueueFamilyProperties queue_families;
    PFN_vkCreateDevice create_device;
    PFN_vkGetDeviceProcAddr get_device_proc;
    PFN_vkCreateMetalSurfaceEXT create_surface;
    PFN_vkGetPhysicalDeviceSurfaceCapabilitiesKHR surface_caps;
    PFN_vkGetPhysicalDeviceSurfaceFormatsKHR surface_formats;
    LOAD(enumerate, instance, vkEnumeratePhysicalDevices);
    LOAD(queue_families, instance, vkGetPhysicalDeviceQueueFamilyProperties);
    LOAD(create_device, instance, vkCreateDevice);
    LOAD(get_device_proc, instance, vkGetDeviceProcAddr);
    LOAD(create_surface, instance, vkCreateMetalSurfaceEXT);
    LOAD(surface_caps, instance, vkGetPhysicalDeviceSurfaceCapabilitiesKHR);
    LOAD(surface_formats, instance, vkGetPhysicalDeviceSurfaceFormatsKHR);

    uint32_t gpu_count = 1;
    VkPhysicalDevice gpu;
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
    VkPhysicalDeviceVulkan12Features f12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, .timelineSemaphore = VK_TRUE};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &f12, .queueCreateInfoCount = 1,
                              .pQueueCreateInfos = &qci, .enabledExtensionCount = 1,
                              .ppEnabledExtensionNames = device_extensions};
    VkDevice device;
    CHECK(create_device(gpu, &dci, NULL, &device));

#define DLOAD(var, name) PFN_##name var = (PFN_##name)get_device_proc(device, #name); if (!var) FAIL("no " #name)
    DLOAD(get_queue, vkGetDeviceQueue);
    DLOAD(create_swapchain, vkCreateSwapchainKHR);
    DLOAD(get_images, vkGetSwapchainImagesKHR);
    DLOAD(acquire, vkAcquireNextImageKHR);
    DLOAD(queue_present, vkQueuePresentKHR);
    DLOAD(queue_submit, vkQueueSubmit);
    DLOAD(queue_wait_idle, vkQueueWaitIdle);
    DLOAD(create_pool, vkCreateCommandPool);
    DLOAD(alloc_cmd, vkAllocateCommandBuffers);
    DLOAD(begin_cmd, vkBeginCommandBuffer);
    DLOAD(end_cmd, vkEndCommandBuffer);
    DLOAD(barrier, vkCmdPipelineBarrier);
    DLOAD(clear, vkCmdClearColorImage);
    DLOAD(create_semaphore, vkCreateSemaphore);
    DLOAD(create_fence, vkCreateFence);
    DLOAD(wait_fences, vkWaitForFences);
    DLOAD(reset_fences, vkResetFences);
    DLOAD(reset_cmd, vkResetCommandBuffer);
    DLOAD(signal_semaphore, vkSignalSemaphore);
    VkQueue queue;
    get_queue(device, 0, 0, &queue);

    CAMetalLayer *layer = [CAMetalLayer layer];
    VkMetalSurfaceCreateInfoEXT sci = {.sType = VK_STRUCTURE_TYPE_METAL_SURFACE_CREATE_INFO_EXT,
                                       .pLayer = layer};
    VkSurfaceKHR surface;
    CHECK(create_surface(instance, &sci, NULL, &surface));

    VkSurfaceCapabilitiesKHR caps;
    CHECK(surface_caps(gpu, surface, &caps));
    
    uint32_t format_count = 1;
    VkSurfaceFormatKHR format;
    VkResult formats = surface_formats(gpu, surface, &format_count, &format);
    if ((formats != VK_SUCCESS && formats != VK_INCOMPLETE) || format_count == 0) FAIL("no surface format");

    VkSwapchainCreateInfoKHR sc = {.sType = VK_STRUCTURE_TYPE_SWAPCHAIN_CREATE_INFO_KHR, .surface = surface,
        .minImageCount = IMAGES, .imageFormat = format.format, .imageColorSpace = format.colorSpace,
        .imageExtent = {256, 128}, .imageArrayLayers = 1,
        .imageUsage = VK_IMAGE_USAGE_COLOR_ATTACHMENT_BIT | VK_IMAGE_USAGE_TRANSFER_DST_BIT,
        .imageSharingMode = VK_SHARING_MODE_EXCLUSIVE, .preTransform = VK_SURFACE_TRANSFORM_IDENTITY_BIT_KHR,
        .compositeAlpha = VK_COMPOSITE_ALPHA_OPAQUE_BIT_KHR, .presentMode = VK_PRESENT_MODE_FIFO_KHR, .clipped = VK_TRUE};
    VkSwapchainKHR swapchain;
    CHECK(create_swapchain(device, &sc, NULL, &swapchain));

    uint32_t image_count = 0;
    CHECK(get_images(device, swapchain, &image_count, NULL));
    if (image_count < IMAGES) FAIL("swapchain has %u images, expected at least %d", image_count, IMAGES);
    VkImage images[8];
    if (image_count > 8) FAIL("too many images");
    CHECK(get_images(device, swapchain, &image_count, images));


    VkCommandPoolCreateInfo pci = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO,
                                   .flags = VK_COMMAND_POOL_CREATE_RESET_COMMAND_BUFFER_BIT};
    VkCommandPool pool;
    CHECK(create_pool(device, &pci, NULL, &pool));
    VkCommandBuffer cmds[FRAMES];
    VkCommandBufferAllocateInfo cai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
                                       .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = FRAMES};
    CHECK(alloc_cmd(device, &cai, &cmds[0]));
    VkSemaphoreTypeCreateInfo timeline_type = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
                                               .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
    VkSemaphoreCreateInfo timeline_info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &timeline_type};
    VkSemaphoreCreateInfo binary_info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkSemaphore gate, acquired[FRAMES], rendered[FRAMES];
    CHECK(create_semaphore(device, &timeline_info, NULL, &gate));
    for (int i = 0; i < FRAMES; i++) {
        CHECK(create_semaphore(device, &binary_info, NULL, &acquired[i]));
        CHECK(create_semaphore(device, &binary_info, NULL, &rendered[i]));
    }

    gate_signaller.device = device;
    gate_signaller.signal = signal_semaphore;
    gate_signaller.semaphore = gate;
    pthread_mutex_init(&gate_signaller.lock, NULL);
    pthread_cond_init(&gate_signaller.changed, NULL);
    pthread_t signaller;
    pthread_create(&signaller, NULL, signal_gate, NULL);

    uint64_t worst = 0;
    for (int frame = 0; frame < FRAMES; frame++) {
        uint32_t index;
        uint64_t start = now_ns();
        VkResult got = acquire(device, swapchain, 5 * ONE_SECOND_NS, acquired[frame], VK_NULL_HANDLE, &index);
        uint64_t took = now_ns() - start;
        if (got != VK_SUCCESS && got != VK_SUBOPTIMAL_KHR) FAIL("acquire of frame %d returned %d", frame, got);
        if (took > worst) worst = took;
        printf("frame %d: acquire took %.1f ms\n", frame, took / 1e6);
        pthread_mutex_lock(&gate_signaller.lock);
        gate_signaller.acquired = frame + 1;
        pthread_cond_broadcast(&gate_signaller.changed);
        pthread_mutex_unlock(&gate_signaller.lock);

        VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                                       .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
        CHECK(begin_cmd(cmds[frame], &bi));
        VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        VkImageMemoryBarrier to_dst = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
            .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
            .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = images[index], .subresourceRange = range};
        barrier(cmds[frame], VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &to_dst);
        VkClearColorValue color = {.float32 = {frame / (float)FRAMES, 0.25f, 0.5f, 1.0f}};
        clear(cmds[frame], images[index], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &color, 1, &range);
        VkImageMemoryBarrier to_present = to_dst;
        to_present.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        to_present.dstAccessMask = 0;
        to_present.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        to_present.newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        barrier(cmds[frame], VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0, 0, NULL, 0, NULL, 1, &to_present);
        CHECK(end_cmd(cmds[frame]));

        uint64_t wait_values[2] = {0, (uint64_t)frame + 1};
        VkSemaphore waits[2] = {acquired[frame], gate};
        VkPipelineStageFlags stages[2] = {VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT};
        if (queue_order) {
            /* A submit of its own holds the queue on the gate. The clear and the present behind it wait for
             * nothing that is unresolved, but the GPU runs them only after the gate opens. */
            VkTimelineSemaphoreSubmitInfo hold_values = {.sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
                .waitSemaphoreValueCount = 1, .pWaitSemaphoreValues = &wait_values[1]};
            VkSubmitInfo hold = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &hold_values,
                .waitSemaphoreCount = 1, .pWaitSemaphores = &gate, .pWaitDstStageMask = &stages[1]};
            CHECK(queue_submit(queue, 1, &hold, VK_NULL_HANDLE));
        }
        VkTimelineSemaphoreSubmitInfo timeline = {.sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
            .waitSemaphoreValueCount = queue_order ? 1 : 2, .pWaitSemaphoreValues = wait_values};
        VkSubmitInfo si = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &timeline, .waitSemaphoreCount = queue_order ? 1 : 2,
            .pWaitSemaphores = waits, .pWaitDstStageMask = stages, .commandBufferCount = 1, .pCommandBuffers = &cmds[frame],
            .signalSemaphoreCount = 1, .pSignalSemaphores = &rendered[frame]};
        CHECK(queue_submit(queue, 1, &si, VK_NULL_HANDLE));
        VkPresentInfoKHR pi = {.sType = VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1,
            .pWaitSemaphores = &rendered[frame], .swapchainCount = 1, .pSwapchains = &swapchain, .pImageIndices = &index};
        VkResult presented = queue_present(queue, &pi);
        if (presented != VK_SUCCESS && presented != VK_SUBOPTIMAL_KHR) FAIL("present of frame %d returned %d", frame, presented);
    }
    pthread_mutex_lock(&gate_signaller.lock);
    gate_signaller.acquired = FRAMES + 10;
    pthread_cond_broadcast(&gate_signaller.changed);
    pthread_mutex_unlock(&gate_signaller.lock);
    pthread_join(signaller, NULL);
    CHECK(queue_wait_idle(queue));

    printf("longest acquire: %.1f ms (limit %.1f ms)\n", worst / 1e6, STALL_LIMIT_NS / 1e6);
    if (worst > STALL_LIMIT_NS) FAIL("an acquire waited for presents that wait for the pacer's own later work");
    printf("kk-frame-latency (%s): ok\n", scenario);
    return 0;
}
