# Experimental AGX write probe

The M4 Max read-only measurements demonstrate that MaxGPUAbsolutePower changes without QuietInference writes. GPUMaxPower is a separate ceiling and PPMGPUPowerMax varies by system power mode. Neither is assumed to be a safe reset value.

Close QuietInference and any other GPU tuning programs. Select Automatic power mode and keep Apple's automatic fan control enabled. Start a sustained inference workload. Run:

```sh
./scripts/Probe.command
```

This compiles a separate copy of the native helper and requests administrator privileges. The probe only runs when the requested 6 W target is below the current target and the observed PPM budget equals the hardware ceiling. It records the pre-write reading, makes one downward write and samples raw driver readings for up to 20 seconds. It never repeatedly reapplies the requested target. The IOKit return code, dynamic target, system budget and filtered power are printed.

The original snapshot is not a verified stock reset value. The probe attempts to restore that snapshot only if the driver still reports exactly the requested target and the system budget has not been reduced. If uncertain, it retains the recovery record and asks for a restart instead of raising the target against a changed system budget. Even exact readback does not establish that the normal dynamic policy has resumed. Restart the Mac before additional tests if any doubt remains; after restarting, the regular recovery helper can clear an old-boot record without writing the GPU.

This is a diagnostic only; the normal GUI write and restore protocol retains its prior strict checks. No actual M4 Max write test or macOS build has been performed by the author of this change.
