// SPDX-License-Identifier: MPL-2.0

/*
 * Console probe for two things Streamline does with semaphores on Wine. First, it creates a timeline
 * and a binary semaphore with an exportable Win32 handle type. The probe prints what
 * vkCreateSemaphore returns and whether vkWaitSemaphores and vkGetSemaphoreCounterValue survive the
 * handle. Second, Reflex (NvLowLatencyVk.dll) calls nvapi64.dll's InitLowLatencyDevice and Sleep
 * and then waits on the returned semaphore. The probe does the same: Sleep(5) must let a wait for 5
 * succeed. It needs no window, and it exits 1 when the Reflex semaphore check fails. Build it with llvm-mingw and run it with the runtime's Wine:
 *
 *   aarch64-w64-mingw32-clang -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/wine-vulkan-semaphores.c -o "$TMPDIR/wine-vulkan-semaphores.exe"
 *   wine "$TMPDIR/wine-vulkan-semaphores.exe"
 */

#define VK_NO_PROTOTYPES
#define VK_USE_PLATFORM_WIN32_KHR
#include <windows.h>
#include <stdio.h>
#include <vulkan/vulkan.h>

static PFN_vkGetInstanceProcAddr get_instance_proc;

#define LOAD(var, instance, name) PFN_##name var = (PFN_##name)get_instance_proc(instance, #name); \
    if (!var) { printf("no " #name "\n"); return 1; }

static void try_create(VkDevice device, PFN_vkCreateSemaphore create, PFN_vkWaitSemaphores wait,
                       PFN_vkGetSemaphoreCounterValue counter, PFN_vkGetSemaphoreWin32HandleKHR get_handle, const char *label, int timeline, uint32_t handle_types)
{
    VkSemaphoreTypeCreateInfo type = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO,
                                      .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
    VkExportSemaphoreWin32HandleInfoKHR win32 = {.sType = VK_STRUCTURE_TYPE_EXPORT_SEMAPHORE_WIN32_HANDLE_INFO_KHR,
                                                 .dwAccess = GENERIC_ALL};
    VkExportSemaphoreCreateInfo exp = {.sType = VK_STRUCTURE_TYPE_EXPORT_SEMAPHORE_CREATE_INFO, .handleTypes = handle_types};
    const void *chain = NULL;
    if (handle_types) { win32.pNext = chain; chain = &win32; exp.pNext = chain; chain = &exp; }
    if (timeline) { type.pNext = chain; chain = &type; }
    VkSemaphoreCreateInfo info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = chain};
    VkSemaphore semaphore = VK_NULL_HANDLE;
    VkResult res = create(device, &info, NULL, &semaphore);
    printf("%s: vkCreateSemaphore = %d, handle %p\n", label, res, (void *)semaphore);
    fflush(stdout);
    if (handle_types) {
        VkSemaphoreGetWin32HandleInfoKHR hi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_GET_WIN32_HANDLE_INFO_KHR,
                                               .semaphore = semaphore, .handleType = handle_types};
        HANDLE handle = NULL;
        res = get_handle(device, &hi, &handle);
        printf("%s: vkGetSemaphoreWin32HandleKHR = %d, handle %p\n", label, res, handle);
        fflush(stdout);
    }
    if (!timeline) return;
    uint64_t value = 99;
    res = counter(device, semaphore, &value);
    printf("%s: counter = %d value %llu\n", label, res, (unsigned long long)value);
    fflush(stdout);
    uint64_t zero = 0;
    VkSemaphoreWaitInfo wi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1,
                              .pSemaphores = &semaphore, .pValues = &zero};
    res = wait(device, &wi, 1000000000ull);
    printf("%s: wait = %d\n", label, res);
    fflush(stdout);
}

int main(void)
{
    HMODULE lib = LoadLibraryA("vulkan-1.dll");
    if (!lib) { printf("no vulkan-1.dll\n"); return 1; }
    get_instance_proc = (PFN_vkGetInstanceProcAddr)GetProcAddress(lib, "vkGetInstanceProcAddr");
    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "wine-vulkan-semaphores",
                             .apiVersion = VK_API_VERSION_1_2};
    VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    VkInstance instance;
    VkResult res = create_instance(&ici, NULL, &instance);
    printf("vkCreateInstance = %d\n", res);
    if (res) return 1;
    LOAD(enumerate, instance, vkEnumeratePhysicalDevices);
    LOAD(create_device, instance, vkCreateDevice);
    LOAD(get_device_proc, instance, vkGetDeviceProcAddr);
    LOAD(ext_props, instance, vkGetPhysicalDeviceExternalSemaphoreProperties);
    uint32_t n = 1;
    VkPhysicalDevice gpu;
    enumerate(instance, &n, &gpu);

    uint32_t types[] = {VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_WIN32_BIT, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_WIN32_KMT_BIT};
    for (int i = 0; i < 2; i++) {
        VkPhysicalDeviceExternalSemaphoreInfo qi = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_EXTERNAL_SEMAPHORE_INFO,
                                                    .handleType = types[i]};
        VkExternalSemaphoreProperties qp = {.sType = VK_STRUCTURE_TYPE_EXTERNAL_SEMAPHORE_PROPERTIES};
        ext_props(gpu, &qi, &qp);
        printf("properties for handle type %#x: export-from-import %#x, compatible %#x, features %#x\n", types[i],
               qp.exportFromImportedHandleTypes, qp.compatibleHandleTypes, qp.externalSemaphoreFeatures);
    }

    float priority = 1.0f;
    VkDeviceQueueCreateInfo qci = {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &priority};
    const char *exts[] = {"VK_KHR_external_semaphore", "VK_KHR_external_semaphore_win32"};
    VkPhysicalDeviceVulkan12Features f12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, .timelineSemaphore = VK_TRUE};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &f12, .queueCreateInfoCount = 1,
                              .pQueueCreateInfos = &qci, .enabledExtensionCount = 2, .ppEnabledExtensionNames = exts};
    VkDevice device;
    res = create_device(gpu, &dci, NULL, &device);
    printf("vkCreateDevice = %d\n", res);
    if (res) return 1;
    PFN_vkCreateSemaphore create = (PFN_vkCreateSemaphore)get_device_proc(device, "vkCreateSemaphore");
    PFN_vkWaitSemaphores wait = (PFN_vkWaitSemaphores)get_device_proc(device, "vkWaitSemaphores");
    PFN_vkGetSemaphoreCounterValue counter = (PFN_vkGetSemaphoreCounterValue)get_device_proc(device, "vkGetSemaphoreCounterValue");

    PFN_vkGetSemaphoreWin32HandleKHR get_handle = (PFN_vkGetSemaphoreWin32HandleKHR)get_device_proc(device, "vkGetSemaphoreWin32HandleKHR");
    if (!get_handle) { printf("no vkGetSemaphoreWin32HandleKHR\n"); return 1; }
    try_create(device, create, wait, counter, get_handle, "plain timeline", 1, 0);
    try_create(device, create, wait, counter, get_handle, "timeline, OPAQUE_WIN32", 1, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_WIN32_BIT);
    try_create(device, create, wait, counter, get_handle, "timeline, OPAQUE_WIN32_KMT", 1, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_WIN32_KMT_BIT);
    try_create(device, create, wait, counter, get_handle, "binary, OPAQUE_WIN32", 0, VK_EXTERNAL_SEMAPHORE_HANDLE_TYPE_OPAQUE_WIN32_BIT);

    HMODULE nvapi = LoadLibraryA("nvapi64.dll");
    typedef void *(__cdecl *PFN_queryInterface)(unsigned id);
    PFN_queryInterface query = nvapi ? (PFN_queryInterface)GetProcAddress(nvapi, "nvapi_QueryInterface") : NULL;
    if (!query) { printf("reflex: no nvapi64.dll\n"); return 1; }
    typedef int (__cdecl *PFN_init)(VkDevice, VkSemaphore *);
    typedef int (__cdecl *PFN_sleep)(VkDevice, uint64_t);
    typedef int (__cdecl *PFN_destroy)(VkDevice);
    PFN_init init = (PFN_init)query(0x5c1696b6);
    PFN_sleep sleep_ = (PFN_sleep)query(0x36732b1e);
    PFN_destroy destroy = (PFN_destroy)query(0x11a5932b);
    if (!init || !sleep_ || !destroy) {
        printf("reflex: nvapi64.dll lacks the low latency ids (init %p, sleep %p, destroy %p)\n", (void *)init, (void *)sleep_, (void *)destroy);
        return 1;
    }
    VkSemaphore reflex = VK_NULL_HANDLE;
    int status = init(device, &reflex);
    printf("reflex: init = %d, semaphore %p\n", status, (void *)reflex);
    fflush(stdout);
    if (status != 0 || !reflex) { printf("reflex: FAIL: no semaphore to wait on\n"); return 1; }
    uint64_t value = 5;
    VkSemaphoreWaitInfo wi = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1,
                              .pSemaphores = &reflex, .pValues = &value};
    res = wait(device, &wi, 100000000ull);
    printf("reflex: wait for 5 before Sleep = %d (VK_TIMEOUT is %d)\n", res, VK_TIMEOUT);
    if (res != VK_TIMEOUT) { printf("reflex: FAIL\n"); return 1; }
    status = sleep_(device, 5);
    res = wait(device, &wi, 1000000000ull);
    printf("reflex: Sleep(5) = %d, wait for 5 = %d\n", status, res);
    if (status != 0 || res != VK_SUCCESS) { printf("reflex: FAIL\n"); return 1; }
    sleep_(device, 3);
    uint64_t now = 0;
    counter(device, reflex, &now);
    printf("reflex: counter after Sleep(3) = %llu\n", (unsigned long long)now);
    if (now != 5) { printf("reflex: FAIL: the semaphore went backwards\n"); return 1; }
    destroy(device);
    printf("done\n");
    return 0;
}
