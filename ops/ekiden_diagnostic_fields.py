"""Version 1 production diagnostic fields. The runner uses the same closed catalog."""

LIMITS = "BUILD_LIMITS_INVALID"
IMAGE = "BUILD_IMAGE_UNAVAILABLE"
OBSERVED = "observed"
UNAVAILABLE = "UNAVAILABLE"

FIELDS = {
    "build": {
        "builder_identity": (True, "bool", LIMITS),
        "builder_driver": ("docker-container", ("docker-container", "other"), LIMITS),
        "builder_node_count_match": (True, "bool", LIMITS),
        "endpoint_type": ("unix", ("unix", "other"), LIMITS),
        "endpoint_match": (True, "bool", LIMITS),
        "builder_exists": (True, "bool", IMAGE),
        "builder_running": (True, "bool", IMAGE),
        "builder_image_match": (True, "bool", IMAGE),
        "host_memory": (1610612736, "int", LIMITS),
        "host_memory_swap": (1610612736, "int", LIMITS),
        "cpu_period": (100000, "int", LIMITS),
        "cpu_quota": (125000, "int", LIMITS),
        "network_mode_match": (True, "bool", LIMITS),
        "cgroup_namespace": ("private", ("private", "other"), LIMITS),
        "mounts_match": (True, "bool", LIMITS),
        "arguments_match": (True, "bool", LIMITS),
        "cgroup_v2": (True, "bool", LIMITS),
        "docker_parent_match": (True, "bool", LIMITS),
        "memory_max": (1610612736, "limit", LIMITS),
        "cpu_max": ("125000 100000", "cpu", LIMITS),
        "memory_swap_max": (0, "limit", LIMITS),
        "node_image_available": (True, "bool", IMAGE),
        "buildkit_image_available": (True, "bool", IMAGE),
    },
    "system": {**{name: (OBSERVED, "int", UNAVAILABLE) for name in (
        "cpu_count", "memory_total_bytes", "memory_available_bytes", "swap_total_bytes",
        "swap_used_bytes", "disk_total_bytes", "disk_free_bytes", "docker_filesystem_used_bytes",
        "docker_images_bytes", "docker_containers_bytes", "docker_volumes_bytes", "docker_build_cache_bytes",
        "builder_memory_current_bytes", "builder_swap_current_bytes", "builder_oom_count",
        "builder_oom_kill_count", "system_uptime_seconds")},
        **{name: (OBSERVED, "number", UNAVAILABLE) for name in (
            "load_1m", "load_5m", "load_15m", "cpu_busy_percent")},
        "reboot_required": (OBSERVED, "bool", UNAVAILABLE),
    },
    "release": {
        "recorded_sha": (OBSERVED, "sha", UNAVAILABLE),
        "running_image_revision": (OBSERVED, "sha", UNAVAILABLE),
        "image_identity_match": (True, "bool", "IMAGE_IDENTITY_MISMATCH"),
        "release_consistent": (True, "bool", "RELEASE_MISMATCH"),
        "activated_at": (OBSERVED, "time", UNAVAILABLE),
        "pending_activation": (OBSERVED, "bool", UNAVAILABLE),
        "last_deploy_result": (OBSERVED, ("success", "failure"), UNAVAILABLE),
        "last_failure_stage": (OBSERVED, ("source_fetch", "source_resource_probe", "source_image_build",
            "source_build_complete", "source_health_check", "source_complete"), UNAVAILABLE),
        "last_failure_code": (OBSERVED, (LIMITS, IMAGE, "SOURCE_BUILD_FAILED", "SOURCE_HEALTH_FAILED"), UNAVAILABLE),
    },
    "health": {
        "web_running": (True, "bool", "WEB_STOPPED"),
        "web_health": ("healthy", ("starting", "healthy", "unhealthy", "none"), "WEB_UNHEALTHY"),
        "web_restart_count": (OBSERVED, "int", UNAVAILABLE),
        "web_uptime_seconds": (OBSERVED, "int", UNAVAILABLE),
        "http_health": (True, "bool", "HTTP_HEALTH_FAILED"),
    },
}
