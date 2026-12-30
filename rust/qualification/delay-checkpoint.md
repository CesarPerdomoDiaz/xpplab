# Restarting a fixed-grid source delay model

Save the complete accepted history when a retarded equation must continue in a later process. Loading with the original model and parameter configuration restores the current state, stage interpolation history and physical clock. The example runs 16 steps, saves the result, then continues for another 112. Each destination must be a new file.

```sh
xpplab-rs delay-checkpoint rust/qualification/delay-jump.ode --steps 16 --save first.dde
xpplab-rs delay-checkpoint rust/qualification/delay-jump.ode --steps 112 --restore first.dde --save final.dde
```

The report contains physical start/end time, completed and cumulative steps, attempted RHS calls, final state and auxiliary values, interpolation mode and digests for the configuration and checkpoint. The Rust `delay::DelaySession` API also supports one-step observation. It uses the same fixed-step RK4 stages as a regular source run. Every step must produce finite states and auxiliary values within BOUND. If a candidate fails, its changes to state and interpolation history are rolled back. Cancellation returns the last complete step. Each call accepts up to 128 million estimated instructions, with at most one million committed steps per checkpoint lineage. [Implementation](../crates/core/src/source_dynamics/checkpoint.rs) · [Failure and identity tests](../crates/core/tests/delay_checkpoint.rs)

The version 1 file stores every history ordinate as little-endian binary64, newest first. The configuration SHA-256 covers original source bytes, hashes of resolved resources, actual table samples, parameter and initial values, resolved lag vector, physical start time, DT, BOUND, interpolation settings and evaluator selection. A separate checksum covers the version, configuration, completed steps, clock and history data. Restore verifies both digests, exact geometry, finite ordinates and the repeated-addition clock. Binary checksums detect accidental damage. Reuse trusted checkpoint files and the same numerical build when bit-for-bit reproducibility matters.

## Delayed discontinuities

The independent model uses a zero history and a unit jump at time zero with two retarded terms of strengths 0.5 and 0.25, at lags 7/16 and 3/4. The method-of-steps solution propagates each lag combination as a shifted polynomial. The experiment compared every state and delayed auxiliary value through physical time 4. At each resolution it also split the Rust run across five processes, including checkpoints before, at and after the initial history left the ring. The final file matched the uninterrupted run byte for byte. All eight C/Rust comparisons gave identical values at C's binary32 output precision. [Source](delay-jump.ode) · [Closed-form comparison](delay_checkpoint.py) · [Windows observations](cycle-v-delay-checkpoint-windows.json)

| DT | Historical maximum state error | Stage-relative maximum state error |
|---:|---:|---:|
| 1/32 | 0.08112 | 0.06242 |
| 1/64 | 0.04081 | 0.03116 |
| 1/128 | 0.02047 | 0.01557 |
| 1/256 | 0.01025 | 0.00778 |

Both interpolation modes show approximately first-order convergence on this jump. At DT = 1/256 the maximum delayed auxiliary errors were 0.00689 and 0.00610 respectively. The algorithm supports the source engine’s existing constant and parameter-valued lags. Adaptive steps, variable lags and automatic discontinuity localization remain outside this restart format.

```sh
python rust/qualification/delay_checkpoint.py --cli rust/target/release/xpplab-rs \
  --engine build/engine/libxppe.so --output delay-checkpoint.json
```
