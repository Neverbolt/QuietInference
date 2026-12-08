// Read-only CLPC diagnostics: no writes, no user-client calls.
import Foundation
import IOKit

func findServices(_ name: String) -> [io_service_t] {
    guard let matching = IOServiceMatching(name) else { return [] }
    var iterator: io_iterator_t = 0
    guard IOServiceGetMatchingServices(kIOMainPortDefault, matching, &iterator) == KERN_SUCCESS else {
        return []
    }
    defer { IOObjectRelease(iterator) }
    var services: [io_service_t] = []
    while true {
        let service = IOIteratorNext(iterator)
        if service == 0 { break }
        services.append(service)
    }
    return services
}

var services = findServices("AppleCLPC")
if services.isEmpty {
    services = findServices("AppleT6041CLPC")
}
guard services.count == 1 else {
    for service in services { IOObjectRelease(service) }
    print("Expected one CLPC service; found \(services.count). No values changed.")
    exit(1)
}
let service = services[0]
defer { IOObjectRelease(service) }
let className = IOObjectCopyClass(service)?.takeRetainedValue() as String? ?? "unknown"
print("CLPC class: \(className)")
print("Read-only probe; raw registry values, no assumed watt conversion.")
let keys = [
    "~pkg-avg-max-power",
    "~pkg-lowpeak-max-power",
    "~pkg-power-zone-target-0",
    "~pkg-power-split-gpu-fraction",
    "\u{0060}pkg-avg-therm-power-target",
    "\u{0060}pkg-low-power-target",
    "pkg-avg-therm-power-target",
    "pkg-low-power-target",
    "\u{0060}gpu-avg-power-target",
    "gpu-avg-power-target",
    "#pkg-avg-therm-power-target-tc",
    "#pkg-low-power-target-tc"
]
for sample in 0..<6 {
    print("--- \(sample * 2)s ---")
    for key in keys {
        let value = IORegistryEntryCreateCFProperty(service, key as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue()
        if let n = value as? NSNumber {
            let signed = n.int64Value
            if signed < 0 {
                print("\(key)=\(n) (signed64: \(signed))")
            } else {
                print("\(key)=\(n)")
            }
        } else if let value = value {
            print("\(key)=present (non-numeric; CF type \(CFGetTypeID(value)))")
        } else {
            print("\(key)=unavailable")
        }
    }
    fflush(stdout)
    if sample < 5 { Thread.sleep(forTimeInterval: 2) }
}
