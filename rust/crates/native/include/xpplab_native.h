/* XPP Lab native ABI 1. No caller ever receives a Rust pointer. */
#ifndef XPPLAB_NATIVE_H
#define XPPLAB_NATIVE_H
#include <stddef.h>
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
uint32_t xpr_version(void);
/* UTF-8 sources <=64 KiB. A returned handle owns its metadata, including a
   parse diagnostic on failure. Zero indicates the handle could not be allocated. */
uint64_t xpr_model(const uint8_t *source, size_t length);
/* Mode 0 has no resources. Mode 1 supplies UTF-8 name/content pairs, both NUL
   terminated. Mode 2 explicitly authorizes the immediate files of one UTF-8
   absolute directory. Its root and ancestor locations must stay trusted and
   stable during the synchronous parse. Supply nested logical paths in mode 1. */
uint64_t xpr_model_resources(const uint8_t *source,size_t length,uint32_t mode,const uint8_t *resources,size_t size);
/* Independently releasable handle to the same compiled source and resource snapshot. */
uint64_t xpr_retain_model(uint64_t model);
/* Each request retains the compiled model independently, starts from its
   declared parameters and ICs, and may be run exactly once. */
uint64_t xpr_prepare(uint64_t model);
/* Options are UTF-8 NUL-separated flag/value tokens, <=32 KiB. Operation
   IDs: 1 RHS, 2 integrate, 3 equilibrium, 4 linearization, 5 equilibrium
   branch report, 6 automatic and finite-difference Jacobians. */
int32_t xpr_call(uint64_t request, uint32_t operation, const uint8_t *options, size_t length);
/* Signals integration cancellation. A prepared ticket may be pre-cancelled;
   bounded analysis operations do not consume the integration cancellation flag. */
int32_t xpr_cancel(uint64_t request);
/* 0 success, 1 valid partial trajectory, -1 diagnostic, -2 stale/wrong/pending. */
int32_t xpr_status(uint64_t handle);
/* Required size in BYTES, -1 on invalid handle/block. Null destination or
   insufficient capacity is a size query and writes nothing. Block 0 is UTF-8
   metadata without a NUL terminator. Blocks 1,2,3 are native binary64 time,
   row-major state, row-major auxiliary. RHS uses block 1. Input buffers must
   be valid, initialized and immutable for the synchronous call. Output buffers must be writable and owned
   by the caller for the duration of a call. Model block 4 contains NUL-terminated
   ASCII output column names, in returned order. No returned bytes borrow Rust storage. */
ptrdiff_t xpr_copy(uint64_t handle, uint32_t block, uint8_t *destination, size_t capacity);
/* Idempotent. Running calls and copies retain ownership until they return.
   Released numeric IDs are never reassigned. At most 1024 handles are live. */
int32_t xpr_release(uint64_t handle);
#ifdef __cplusplus
}
#endif
#endif
