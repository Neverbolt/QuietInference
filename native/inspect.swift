// Read-only IOKit probe. No calls to setProperties; no GPU or fan writes.
import Foundation
import IOKit

guard let matching = IOServiceMatching("AGXAccelerator") else {
    fatalError("Cannot create AGX service match")
}
var iterator: io_iterator_t = 0
let result = IOServiceGetMatchingServices(kIOMainPortDefault, matching, &iterator)
guard result == KERN_SUCCESS else {
    fatalError("AGX service matching failed: \(result)")
}
defer { IOObjectRelease(iterator) }
let service = IOIteratorNext(iterator)
guard service != 0 else {
    fatalError("No matching AGX service")
}
defer { IOObjectRelease(service) }
let extra = IOIteratorNext(iterator)
if extra != 0 {
    IOObjectRelease(extra)
    fatalError("More than one AGX service; cannot identify a unique GPU")
}
let keys = [
    "MaxGPUAbsolutePower",
    "PPMGPUPowerMax",
    "GPUMaxPower",
    "FilteredGPUPower",
    "GPUUtilization",
    "getCLPCPowerSamplePeriodKey"
]
let className = IOObjectCopyClass(service)?.takeRetainedValue() as String? ?? "unknown"
print("AGX class: \(className)")
print("Read-only probe; raw registry values (power properties generally in mW)")
for sample in 0..<12 {
    var values: [String] = []
    for key in keys {
        let value = IORegistryEntryCreateCFProperty(service, key as CFString, kCFAllocatorDefault, 0)?.takeRetainedValue()
        if let n = value as? NSNumber {
            values.append("\(key)=\(n)")
        } else {
            values.append("\(key)=unavailable")
        }
    }
    print("\(sample * 2)s " + values.joined(separator: " "))
    fflush(stdout)
    if sample < 11 { Thread.sleep(forTimeInterval: 2) }
}
