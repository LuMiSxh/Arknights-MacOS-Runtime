// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of KosmicKrisp patch 0028 (swapchains with more images than CAMetalLayer allows).
 * Streamline asks for minImageCount 4 although the surface reports 3. CAMetalLayer accepts only 2 or
 * 3 drawables and throws for 4, so an unclamped driver aborts the process.
 *
 * The program creates a CAMetalLayer without a window, wraps it with VK_EXT_metal_surface, creates a
 * swapchain with 4 images, and acquires, clears and presents 12 frames. It loads the driver library
 * directly, needs an Apple GPU, and does not run in `just check`.
 *
 *   cc -O1 -Wall -fobjc-arc -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-swapchain.m -framework Foundation -framework QuartzCore \
 *      -o "$TMPDIR/kk-swapchain"
 *   KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-swapchain"
 *
 * Prints "kk-swapchain: ok" and exits 0 when every check passes.
 */

#define VK_NO_PROTOTYPES
#define VK_USE_PLATFORM_METAL_EXT
#import <QuartzCore/CAMetalLayer.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <vulkan/vulkan.h>

#define FAIL(...) do { printf("kk-swapchain: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)
#define IMAGES 4
#define FRAMES 12
#define ONE_SECOND_NS 1000000000ull

static PFN_vkGetInstanceProcAddr get_instance_proc;

#define LOAD(var, instance, name) var = (PFN_##name)get_instance_proc(instance, #name); \
    if (!var) FAIL("no " #name)

int main(void)
{
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to the path of libvulkan_kosmickrisp.dylib");
    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("dlopen: %s", dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-swapchain",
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
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .queueCreateInfoCount = 1,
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
    VkQueue queue;
    get_queue(device, 0, 0, &queue);

    CAMetalLayer *layer = [CAMetalLayer layer];
    VkMetalSurfaceCreateInfoEXT sci = {.sType = VK_STRUCTURE_TYPE_METAL_SURFACE_CREATE_INFO_EXT,
                                       .pLayer = layer};
    VkSurfaceKHR surface;
    CHECK(create_surface(instance, &sci, NULL, &surface));

    VkSurfaceCapabilitiesKHR caps;
    CHECK(surface_caps(gpu, surface, &caps));
    if (caps.maxImageCount >= IMAGES) FAIL("surface now allows %d images; the test no longer exercises the clamp", IMAGES);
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
    VkCommandBufferAllocateInfo cai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
                                       .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer cmd;
    CHECK(alloc_cmd(device, &cai, &cmd));
    VkSemaphoreCreateInfo semi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO};
    VkFenceCreateInfo fi = {.sType = VK_STRUCTURE_TYPE_FENCE_CREATE_INFO};
    VkSemaphore acquired, rendered;
    VkFence done;
    CHECK(create_semaphore(device, &semi, NULL, &acquired));
    CHECK(create_semaphore(device, &semi, NULL, &rendered));
    CHECK(create_fence(device, &fi, NULL, &done));

    for (int frame = 0; frame < FRAMES; frame++) {
        uint32_t index;
        VkResult got = acquire(device, swapchain, 5 * ONE_SECOND_NS, acquired, VK_NULL_HANDLE, &index);
        if (got != VK_SUCCESS && got != VK_SUBOPTIMAL_KHR) FAIL("acquire of frame %d returned %d", frame, got);

        VkCommandBufferBeginInfo bi = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO,
                                       .flags = VK_COMMAND_BUFFER_USAGE_ONE_TIME_SUBMIT_BIT};
        CHECK(begin_cmd(cmd, &bi));
        VkImageSubresourceRange range = {VK_IMAGE_ASPECT_COLOR_BIT, 0, 1, 0, 1};
        VkImageMemoryBarrier to_dst = {.sType = VK_STRUCTURE_TYPE_IMAGE_MEMORY_BARRIER,
            .dstAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT, .oldLayout = VK_IMAGE_LAYOUT_UNDEFINED,
            .newLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, .srcQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED,
            .dstQueueFamilyIndex = VK_QUEUE_FAMILY_IGNORED, .image = images[index], .subresourceRange = range};
        barrier(cmd, VK_PIPELINE_STAGE_TOP_OF_PIPE_BIT, VK_PIPELINE_STAGE_TRANSFER_BIT, 0, 0, NULL, 0, NULL, 1, &to_dst);
        VkClearColorValue color = {.float32 = {frame / (float)FRAMES, 0.25f, 0.5f, 1.0f}};
        clear(cmd, images[index], VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL, &color, 1, &range);
        VkImageMemoryBarrier to_present = to_dst;
        to_present.srcAccessMask = VK_ACCESS_TRANSFER_WRITE_BIT;
        to_present.dstAccessMask = 0;
        to_present.oldLayout = VK_IMAGE_LAYOUT_TRANSFER_DST_OPTIMAL;
        to_present.newLayout = VK_IMAGE_LAYOUT_PRESENT_SRC_KHR;
        barrier(cmd, VK_PIPELINE_STAGE_TRANSFER_BIT, VK_PIPELINE_STAGE_BOTTOM_OF_PIPE_BIT, 0, 0, NULL, 0, NULL, 1, &to_present);
        CHECK(end_cmd(cmd));

        VkPipelineStageFlags wait_stage = VK_PIPELINE_STAGE_TRANSFER_BIT;
        VkSubmitInfo si = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .waitSemaphoreCount = 1, .pWaitSemaphores = &acquired,
            .pWaitDstStageMask = &wait_stage, .commandBufferCount = 1, .pCommandBuffers = &cmd,
            .signalSemaphoreCount = 1, .pSignalSemaphores = &rendered};
        CHECK(queue_submit(queue, 1, &si, done));
        VkPresentInfoKHR pi = {.sType = VK_STRUCTURE_TYPE_PRESENT_INFO_KHR, .waitSemaphoreCount = 1,
            .pWaitSemaphores = &rendered, .swapchainCount = 1, .pSwapchains = &swapchain, .pImageIndices = &index};
        VkResult presented = queue_present(queue, &pi);
        if (presented != VK_SUCCESS && presented != VK_SUBOPTIMAL_KHR) FAIL("present of frame %d returned %d", frame, presented);
        CHECK(wait_fences(device, 1, &done, VK_TRUE, 5 * ONE_SECOND_NS));
        CHECK(reset_fences(device, 1, &done));
        CHECK(reset_cmd(cmd, 0));
    }
    CHECK(queue_wait_idle(queue));

    printf("kk-swapchain: ok\n");
    return 0;
}
