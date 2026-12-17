// Floorp -> SpoofDPI (local DPI-bypass proxy, started at login by spoofdpi-launch).
// Every site goes through SpoofDPI; local/LAN addresses go direct.
// If SpoofDPI is not running, Floorp falls back to a direct connection.
function FindProxyForURL(url, host) {
  if (isPlainHostName(host) ||
      host === "localhost" ||
      dnsDomainIs(host, ".localhost") ||
      dnsDomainIs(host, ".local") ||
      dnsDomainIs(host, ".lan") ||
      dnsDomainIs(host, ".home.arpa") ||
      dnsDomainIs(host, ".internal") ||
      dnsDomainIs(host, ".localdomain") ||
      host.indexOf(":") !== -1 ||  // IPv6 literal
      // Private IPv4 literals only (a name like 10.example.com still uses the proxy).
      /^(127\.\d+|10\.\d+|192\.168|169\.254|172\.(1[6-9]|2\d|3[01]))\.\d+\.\d+$/.test(host)) {
    return "DIRECT";
  }
  return "PROXY 127.0.0.1:9080; DIRECT";
}
