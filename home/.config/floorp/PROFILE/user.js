// SpoofDPI: every site goes through the local DPI-bypass proxy (127.0.0.1:9080),
// falling back to a direct connection when it is not running. Rules: ../spoofdpi.pac
// To turn this off: delete these lines and restart Floorp.
user_pref("network.proxy.type", 2);
user_pref("network.proxy.autoconfig_url", "file:///home/USER/.config/floorp/spoofdpi.pac");
user_pref("network.proxy.failover_timeout", 10);

// WebGPU: off by default on Linux; needed by browser games (Vulkan via Mesa ANV).
user_pref("dom.webgpu.enabled", true);
