// SPDX-License-Identifier: MPL-2.0

/*
 * Native check of KosmicKrisp patches 0020 to 0022 (VK_NV_low_latency, VK_NV_low_latency2, the
 * VK_NVX stubs, the Win32 handle extension names, and four queues). It loads the
 * driver library directly, so it needs no Wine and no window. It does not run in `just check`: it
 * needs an Apple GPU.
 *
 * The driver lists these extensions and four queues only while LMISXH_AKMOCL_KK_GPU_VENDOR_ID is
 * 10de. This program expects them when that variable is 10de and expects them absent otherwise. With
 * the variable set it also submits to all four queues from separate threads. With MTL_DEBUG_LAYER=1
 * it also runs under Metal's validation layer. Run it both ways:
 *
 *   cc -O1 -Wall -I"$(brew --prefix vulkan-headers)/include" \
 *      tests/native/kosmickrisp-low-latency.c -o "$TMPDIR/kk-low-latency"
 *   KK_DRIVER=<runtime>/lib/libvulkan_kosmickrisp.dylib "$TMPDIR/kk-low-latency"
 *   LMISXH_AKMOCL_KK_GPU_VENDOR_ID=10de KK_DRIVER=... "$TMPDIR/kk-low-latency"
 *
 * Prints "kk-low-latency: ok" and exits 0 when every check passes.
 */

#define VK_NO_PROTOTYPES
#include <dlfcn.h>
#include <pthread.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
#include <vulkan/vulkan.h>

#define FAIL(...) do { printf("kk-low-latency: FAIL: " __VA_ARGS__); printf("\n"); exit(1); } while (0)
#define CHECK(call) do { VkResult r_ = (call); if (r_ != VK_SUCCESS) FAIL("%s returned %d", #call, r_); } while (0)
#define ONE_SECOND_NS 1000000000ull

static PFN_vkGetInstanceProcAddr get_instance_proc;

static int has_extension(VkPhysicalDevice gpu, VkInstance instance, const char *name)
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

#define QUEUE_COUNT 4
#define SUBMITS_PER_THREAD 20
#define TEST_TIMEOUT_SECONDS 20

static void on_timeout(int signal_number)
{
    (void)signal_number;
    printf("kk-low-latency: FAIL: a submit or wait did not finish within %d seconds\n", TEST_TIMEOUT_SECONDS);
    _exit(1);
}

struct device_fns {
    VkDevice device;
    PFN_vkQueueSubmit submit;
    PFN_vkWaitSemaphores wait_semaphores;
    PFN_vkGetSemaphoreCounterValue counter;
};

/* One queue's work: a pre-recorded command buffer, submitted `submits` times. Submit i optionally waits
 * for `wait_value` on `wait_semaphore` and always signals `done_value + i` on `done_semaphore`. */
struct queue_job {
    const struct device_fns *fns;
    VkQueue queue;
    VkCommandBuffer commands;
    VkSemaphore wait_semaphore;
    uint64_t wait_value;
    VkSemaphore done_semaphore;
    uint64_t done_value;
    uint32_t submits;
    VkResult result;
};

static void *run_job(void *argument)
{
    struct queue_job *job = argument;
    job->result = VK_SUCCESS;
    for (uint32_t i = 0; i < job->submits && job->result == VK_SUCCESS; i++) {
        uint64_t wait_value = job->wait_value;
        uint64_t done_value = job->done_value + i;
        VkTimelineSemaphoreSubmitInfo timeline = {.sType = VK_STRUCTURE_TYPE_TIMELINE_SEMAPHORE_SUBMIT_INFO,
                                                  .waitSemaphoreValueCount = job->wait_semaphore ? 1 : 0, .pWaitSemaphoreValues = &wait_value,
                                                  .signalSemaphoreValueCount = 1, .pSignalSemaphoreValues = &done_value};
        VkPipelineStageFlags stage = VK_PIPELINE_STAGE_ALL_COMMANDS_BIT;
        VkSubmitInfo submit = {.sType = VK_STRUCTURE_TYPE_SUBMIT_INFO, .pNext = &timeline,
                               .waitSemaphoreCount = job->wait_semaphore ? 1 : 0, .pWaitSemaphores = &job->wait_semaphore, .pWaitDstStageMask = &stage,
                               .commandBufferCount = 1, .pCommandBuffers = &job->commands,
                               .signalSemaphoreCount = 1, .pSignalSemaphores = &job->done_semaphore};
        job->result = job->fns->submit(job->queue, 1, &submit, VK_NULL_HANDLE);
    }
    return NULL;
}

static void expect_semaphore(const struct device_fns *fns, VkSemaphore semaphore, uint64_t value, const char *what)
{
    VkSemaphoreWaitInfo wait = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1, .pSemaphores = &semaphore, .pValues = &value};
    VkResult r = fns->wait_semaphores(fns->device, &wait, ONE_SECOND_NS * 10);
    if (r != VK_SUCCESS) FAIL("%s: waiting for %llu returned %d", what, (unsigned long long)value, r);
}

static VkSemaphore new_timeline(PFN_vkCreateSemaphore create, VkDevice device)
{
    VkSemaphoreTypeCreateInfo type = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO, .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE};
    VkSemaphoreCreateInfo info = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &type};
    VkSemaphore semaphore;
    CHECK(create(device, &info, NULL, &semaphore));
    return semaphore;
}

/* A command buffer that fills a private 4 KiB buffer, so every submit carries real GPU work. It may be in flight twice. */
static VkCommandBuffer new_fill_commands(VkDevice device, PFN_vkGetDeviceProcAddr device_proc)
{
#define DEVICE_FN(type, name) type name = (type)device_proc(device, #name)
    DEVICE_FN(PFN_vkCreateBuffer, vkCreateBuffer);
    DEVICE_FN(PFN_vkGetBufferMemoryRequirements, vkGetBufferMemoryRequirements);
    DEVICE_FN(PFN_vkAllocateMemory, vkAllocateMemory);
    DEVICE_FN(PFN_vkBindBufferMemory, vkBindBufferMemory);
    DEVICE_FN(PFN_vkCreateCommandPool, vkCreateCommandPool);
    DEVICE_FN(PFN_vkAllocateCommandBuffers, vkAllocateCommandBuffers);
    DEVICE_FN(PFN_vkBeginCommandBuffer, vkBeginCommandBuffer);
    DEVICE_FN(PFN_vkCmdFillBuffer, vkCmdFillBuffer);
    DEVICE_FN(PFN_vkEndCommandBuffer, vkEndCommandBuffer);
#undef DEVICE_FN

    VkBufferCreateInfo bci = {.sType = VK_STRUCTURE_TYPE_BUFFER_CREATE_INFO, .size = 4096, .usage = VK_BUFFER_USAGE_TRANSFER_DST_BIT};
    VkBuffer buffer;
    CHECK(vkCreateBuffer(device, &bci, NULL, &buffer));
    VkMemoryRequirements need;
    vkGetBufferMemoryRequirements(device, buffer, &need);
    uint32_t type = 0;
    while (!(need.memoryTypeBits & (1u << type))) type++;
    VkMemoryAllocateInfo mai = {.sType = VK_STRUCTURE_TYPE_MEMORY_ALLOCATE_INFO, .allocationSize = need.size, .memoryTypeIndex = type};
    VkDeviceMemory memory;
    CHECK(vkAllocateMemory(device, &mai, NULL, &memory));
    CHECK(vkBindBufferMemory(device, buffer, memory, 0));

    VkCommandPoolCreateInfo pci = {.sType = VK_STRUCTURE_TYPE_COMMAND_POOL_CREATE_INFO, .queueFamilyIndex = 0};
    VkCommandPool pool;
    CHECK(vkCreateCommandPool(device, &pci, NULL, &pool));
    VkCommandBufferAllocateInfo cai = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_ALLOCATE_INFO, .commandPool = pool,
                                       .level = VK_COMMAND_BUFFER_LEVEL_PRIMARY, .commandBufferCount = 1};
    VkCommandBuffer commands;
    CHECK(vkAllocateCommandBuffers(device, &cai, &commands));
    VkCommandBufferBeginInfo begin = {.sType = VK_STRUCTURE_TYPE_COMMAND_BUFFER_BEGIN_INFO, .flags = VK_COMMAND_BUFFER_USAGE_SIMULTANEOUS_USE_BIT};
    CHECK(vkBeginCommandBuffer(commands, &begin));
    vkCmdFillBuffer(commands, buffer, 0, VK_WHOLE_SIZE, 0xabcd1234u);
    CHECK(vkEndCommandBuffer(commands));
    return commands;
}

static void run_jobs(struct queue_job *jobs, uint32_t count)
{
    pthread_t threads[QUEUE_COUNT];
    for (uint32_t i = 0; i < count; i++)
        if (pthread_create(&threads[i], NULL, run_job, &jobs[i])) FAIL("pthread_create");
    for (uint32_t i = 0; i < count; i++) {
        pthread_join(threads[i], NULL);
        if (jobs[i].result != VK_SUCCESS) FAIL("a submit returned %d", jobs[i].result);
    }
}

/* The four queues of family 0 take submits from separate threads, and a timeline semaphore signalled on one queue
 * releases a wait on another, whichever submit comes first. */
static void check_queues(VkDevice device, PFN_vkGetDeviceProcAddr device_proc)
{
    signal(SIGALRM, on_timeout);
    alarm(TEST_TIMEOUT_SECONDS);

    PFN_vkGetDeviceQueue get_queue = (PFN_vkGetDeviceQueue)device_proc(device, "vkGetDeviceQueue");
    PFN_vkCreateSemaphore create_semaphore = (PFN_vkCreateSemaphore)device_proc(device, "vkCreateSemaphore");
    struct device_fns fns = {.device = device, .submit = (PFN_vkQueueSubmit)device_proc(device, "vkQueueSubmit"),
                             .wait_semaphores = (PFN_vkWaitSemaphores)device_proc(device, "vkWaitSemaphores"),
                             .counter = (PFN_vkGetSemaphoreCounterValue)device_proc(device, "vkGetSemaphoreCounterValue")};

    VkQueue queues[QUEUE_COUNT];
    VkCommandBuffer commands[QUEUE_COUNT];
    VkSemaphore done[QUEUE_COUNT];
    for (uint32_t i = 0; i < QUEUE_COUNT; i++) {
        get_queue(device, 0, i, &queues[i]);
        if (!queues[i]) FAIL("queue %u of family 0 is null", i);
        for (uint32_t j = 0; j < i; j++) if (queues[j] == queues[i]) FAIL("queues %u and %u are the same handle", j, i);
        commands[i] = new_fill_commands(device, device_proc);
        done[i] = new_timeline(create_semaphore, device);
    }
    VkSemaphore link = new_timeline(create_semaphore, device);

    /* Round 1: every queue submits at once. Queue 1 waits for what queue 0 signals on `link`, queue 0 signals it with its first submit. */
    struct queue_job jobs[QUEUE_COUNT];
    for (uint32_t i = 0; i < QUEUE_COUNT; i++)
        jobs[i] = (struct queue_job){.fns = &fns, .queue = queues[i], .commands = commands[i], .done_semaphore = done[i],
                                     .done_value = 1, .submits = SUBMITS_PER_THREAD};
    jobs[0].done_semaphore = link;
    jobs[1].wait_semaphore = link;
    jobs[1].wait_value = SUBMITS_PER_THREAD;
    run_jobs(jobs, QUEUE_COUNT);
    expect_semaphore(&fns, link, SUBMITS_PER_THREAD, "queue 0 signal");
    for (uint32_t i = 1; i < QUEUE_COUNT; i++) expect_semaphore(&fns, done[i], SUBMITS_PER_THREAD, "round 1");
    printf("round 1: %u threads submitted %u times each, queue 1 waited on queue 0\n", QUEUE_COUNT, SUBMITS_PER_THREAD);

    /* Round 2: queue 2's wait is submitted and returns before queue 3's signal exists. */
    VkSemaphore late = new_timeline(create_semaphore, device);
    struct queue_job waiter = {.fns = &fns, .queue = queues[2], .commands = commands[2], .wait_semaphore = late, .wait_value = 5,
                               .done_semaphore = done[2], .done_value = 100, .submits = 1};
    run_jobs(&waiter, 1);
    uint64_t seen = 0;
    CHECK(fns.counter(device, done[2], &seen));
    if (seen >= 100) FAIL("queue 2 ran before the semaphore it waits on was signalled");
    struct queue_job signaller = {.fns = &fns, .queue = queues[3], .commands = commands[3], .done_semaphore = late, .done_value = 5, .submits = 1};
    run_jobs(&signaller, 1);
    expect_semaphore(&fns, done[2], 100, "wait submitted before the signal");
    printf("round 2: a wait on queue 2 submitted before its signal on queue 3 completed\n");

    alarm(0);
}

int main(void)
{
    const char *driver = getenv("KK_DRIVER");
    if (!driver) FAIL("set KK_DRIVER to libvulkan_kosmickrisp.dylib");
    const char *vendor = getenv("LMISXH_AKMOCL_KK_GPU_VENDOR_ID");
    int spoofed = vendor && strcmp(vendor, "10de") == 0;

    void *lib = dlopen(driver, RTLD_NOW);
    if (!lib) FAIL("%s did not load: %s", driver, dlerror());
    get_instance_proc = (PFN_vkGetInstanceProcAddr)dlsym(lib, "vk_icdGetInstanceProcAddr");
    if (!get_instance_proc) FAIL("no vk_icdGetInstanceProcAddr");

    PFN_vkCreateInstance create_instance = (PFN_vkCreateInstance)get_instance_proc(NULL, "vkCreateInstance");
    VkApplicationInfo app = {.sType = VK_STRUCTURE_TYPE_APPLICATION_INFO, .pApplicationName = "kk-low-latency",
                             .pEngineName = "none", .apiVersion = VK_API_VERSION_1_2};
    VkInstanceCreateInfo ici = {.sType = VK_STRUCTURE_TYPE_INSTANCE_CREATE_INFO, .pApplicationInfo = &app};
    VkInstance instance;
    CHECK(create_instance(&ici, NULL, &instance));

    PFN_vkEnumeratePhysicalDevices enumerate = (PFN_vkEnumeratePhysicalDevices)get_instance_proc(instance, "vkEnumeratePhysicalDevices");
    PFN_vkGetPhysicalDeviceQueueFamilyProperties families = (PFN_vkGetPhysicalDeviceQueueFamilyProperties)get_instance_proc(instance, "vkGetPhysicalDeviceQueueFamilyProperties");
    PFN_vkCreateDevice create_device = (PFN_vkCreateDevice)get_instance_proc(instance, "vkCreateDevice");
    PFN_vkGetDeviceProcAddr device_proc = (PFN_vkGetDeviceProcAddr)get_instance_proc(instance, "vkGetDeviceProcAddr");
    VkPhysicalDevice gpu;
    uint32_t n = 1;
    if (enumerate(instance, &n, &gpu) < 0 || !n) FAIL("no GPU");

    /* Everything Streamline's interposer asks of a device. The first six exist only under the spoof. */
    const char *extensions[] = {"VK_NV_low_latency", "VK_NV_low_latency2", "VK_NVX_binary_import", "VK_NVX_image_view_handle",
                                "VK_KHR_external_memory_win32", "VK_KHR_external_semaphore_win32",
                                "VK_EXT_buffer_device_address", "VK_KHR_timeline_semaphore", "VK_KHR_push_descriptor"};
    const uint32_t extension_count = sizeof(extensions) / sizeof(extensions[0]);
    for (uint32_t i = 0; i < extension_count; i++) {
        int listed = has_extension(gpu, instance, extensions[i]);
        int expected = i >= 6 || spoofed;
        printf("spoof %s: %s %s\n", spoofed ? "on" : "off", extensions[i], listed ? "listed" : "absent");
        if (listed != expected) FAIL("%s should be %s", extensions[i], expected ? "listed" : "absent");
    }
    uint32_t count = 16;
    VkQueueFamilyProperties family_props[16];
    families(gpu, &count, family_props);
    printf("spoof %s: family 0 has %u queue(s)\n", spoofed ? "on" : "off", family_props[0].queueCount);
    if (family_props[0].queueCount != (spoofed ? QUEUE_COUNT : 1u)) FAIL("family 0 has %u queues", family_props[0].queueCount);
    if (!spoofed) {
        printf("kk-low-latency: ok\n");
        return 0;
    }
    /* VK_NV_low_latency2 depends on VK_KHR_present_id and VK_KHR_present_id2. */
    if (!has_extension(gpu, instance, "VK_KHR_present_id") || !has_extension(gpu, instance, "VK_KHR_present_id2"))
        FAIL("VK_NV_low_latency2 needs VK_KHR_present_id and VK_KHR_present_id2");

    /* Streamline's layout: the game's graphics queue, then one extra graphics and two compute queues, all on family 0. */
    float priorities[QUEUE_COUNT] = {1.0f, 1.0f, 0.5f, 0.5f};
    VkDeviceQueueCreateInfo qci[3] = {
        {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &priorities[0]},
        {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 1, .pQueuePriorities = &priorities[1]},
        {.sType = VK_STRUCTURE_TYPE_DEVICE_QUEUE_CREATE_INFO, .queueCount = 2, .pQueuePriorities = &priorities[2]}};
    VkPhysicalDeviceVulkan12Features features12 = {.sType = VK_STRUCTURE_TYPE_PHYSICAL_DEVICE_VULKAN_1_2_FEATURES, .timelineSemaphore = VK_TRUE};
    VkDeviceCreateInfo dci = {.sType = VK_STRUCTURE_TYPE_DEVICE_CREATE_INFO, .pNext = &features12,
                              .queueCreateInfoCount = 3, .pQueueCreateInfos = qci,
                              .enabledExtensionCount = extension_count, .ppEnabledExtensionNames = extensions};
    VkDevice device;
    CHECK(create_device(gpu, &dci, NULL, &device));

    PFN_vkCreateSemaphore create_semaphore = (PFN_vkCreateSemaphore)device_proc(device, "vkCreateSemaphore");
    PFN_vkWaitSemaphores wait_semaphores = (PFN_vkWaitSemaphores)device_proc(device, "vkWaitSemaphores");
    PFN_vkGetSemaphoreCounterValue counter = (PFN_vkGetSemaphoreCounterValue)device_proc(device, "vkGetSemaphoreCounterValue");
    PFN_vkSetLatencySleepModeNV set_mode = (PFN_vkSetLatencySleepModeNV)device_proc(device, "vkSetLatencySleepModeNV");
    PFN_vkLatencySleepNV sleep = (PFN_vkLatencySleepNV)device_proc(device, "vkLatencySleepNV");
    PFN_vkSetLatencyMarkerNV set_marker = (PFN_vkSetLatencyMarkerNV)device_proc(device, "vkSetLatencyMarkerNV");
    PFN_vkGetLatencyTimingsNV get_timings = (PFN_vkGetLatencyTimingsNV)device_proc(device, "vkGetLatencyTimingsNV");
    PFN_vkQueueNotifyOutOfBandNV notify = (PFN_vkQueueNotifyOutOfBandNV)device_proc(device, "vkQueueNotifyOutOfBandNV");
    if (!create_semaphore || !wait_semaphores || !counter) FAIL("no semaphore functions");
    if (!device_proc(device, "vkGetImageViewHandleNVX")) FAIL("vkGetImageViewHandleNVX does not resolve");
    if (!set_mode || !sleep || !set_marker || !get_timings || !notify) FAIL("a VK_NV_low_latency2 function is missing");

    /* Reflex creates its sleep semaphore with the support query chained. */
    int queried = 0;
    VkQueryLowLatencySupportNV query = {.sType = VK_STRUCTURE_TYPE_QUERY_LOW_LATENCY_SUPPORT_NV, .pQueriedLowLatencyData = &queried};
    VkSemaphoreTypeCreateInfo type = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_TYPE_CREATE_INFO, .pNext = &query,
                                      .semaphoreType = VK_SEMAPHORE_TYPE_TIMELINE, .initialValue = 0};
    VkSemaphoreCreateInfo sci = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_CREATE_INFO, .pNext = &type};
    VkSemaphore semaphore;
    CHECK(create_semaphore(device, &sci, NULL, &semaphore));

    VkLatencySleepModeInfoNV mode = {.sType = VK_STRUCTURE_TYPE_LATENCY_SLEEP_MODE_INFO_NV,
                                     .lowLatencyMode = VK_TRUE, .lowLatencyBoost = VK_TRUE, .minimumIntervalUs = 8333};
    CHECK(set_mode(device, VK_NULL_HANDLE, &mode));

    const uint64_t value = 7;
    VkLatencySleepInfoNV sleep_info = {.sType = VK_STRUCTURE_TYPE_LATENCY_SLEEP_INFO_NV, .signalSemaphore = semaphore, .value = value};
    CHECK(sleep(device, VK_NULL_HANDLE, &sleep_info));
    VkSemaphoreWaitInfo wait = {.sType = VK_STRUCTURE_TYPE_SEMAPHORE_WAIT_INFO, .semaphoreCount = 1, .pSemaphores = &semaphore, .pValues = &value};
    CHECK(wait_semaphores(device, &wait, ONE_SECOND_NS));
    uint64_t reached = 0;
    CHECK(counter(device, semaphore, &reached));
    if (reached != value) FAIL("the semaphore should be at %llu, it is at %llu", (unsigned long long)value, (unsigned long long)reached);

    VkSetLatencyMarkerInfoNV marker = {.sType = VK_STRUCTURE_TYPE_SET_LATENCY_MARKER_INFO_NV, .presentID = 1, .marker = VK_LATENCY_MARKER_SIMULATION_START_NV};
    set_marker(device, VK_NULL_HANDLE, &marker);

    VkLatencyTimingsFrameReportNV report = {.sType = VK_STRUCTURE_TYPE_LATENCY_TIMINGS_FRAME_REPORT_NV};
    VkGetLatencyMarkerInfoNV timings = {.sType = VK_STRUCTURE_TYPE_GET_LATENCY_MARKER_INFO_NV, .timingCount = 5, .pTimings = &report};
    get_timings(device, VK_NULL_HANDLE, &timings);
    if (timings.timingCount != 0) FAIL("the driver keeps no timings, it reported %u", timings.timingCount);

    VkOutOfBandQueueTypeInfoNV band = {.sType = VK_STRUCTURE_TYPE_OUT_OF_BAND_QUEUE_TYPE_INFO_NV, .queueType = VK_OUT_OF_BAND_QUEUE_TYPE_RENDER_NV};
    VkQueue queue;
    PFN_vkGetDeviceQueue get_queue = (PFN_vkGetDeviceQueue)device_proc(device, "vkGetDeviceQueue");
    get_queue(device, 0, 0, &queue);
    notify(queue, &band);

    printf("sleep signalled the semaphore to %llu within one second\n", (unsigned long long)reached);
    check_queues(device, device_proc);
    printf("kk-low-latency: ok\n");
    return 0;
}
