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
/* Lossless editor, including opaque and post-done bytes. A document owns up to
   2 MiB of source plus bounded undo history. Up to 16 live documents and 32
   live edit snapshots share the process. In-flight calls/copies retain these
   reservations after release. Creation metadata never changes.
   xpr_edit returns an independently releasable snapshot or diagnostic. UTF-8
   options are NUL-separated tokens <=4096 bytes, without a trailing NUL.
   snapshot reads the current revision. All other operations require the exact
   revision: items, refs NAME, set parameter|initial|setting NAME VALUE,
   insert DECLARATION, expression NAME EXPR, rename OLD NEW, remove NAME, undo, redo. Success
   block 0 gives the revision/hash and block 4 holds a byte-exact source copy.
   Zero means invalid document handle or no free result handle. */
uint64_t xpr_document(const uint8_t *source, size_t length);
uint64_t xpr_edit(uint64_t document, uint64_t revision, const uint8_t *options, size_t length);
/* Independently releasable handle to the same compiled source and resource snapshot. */
uint64_t xpr_retain_model(uint64_t model);
/* Atomic --param/--initial overrides use the xpr_call option encoding. Returns
   a new independently owned model or a diagnostic handle. A failed operation
   preserves the input model and its parameter-dependent table samples. */
uint64_t xpr_configure(uint64_t model, const uint8_t *options, size_t length);
/* Each request retains the compiled model independently, starts from its
   declared parameters and ICs, and may be run exactly once. */
uint64_t xpr_prepare(uint64_t model);
/* Options are UTF-8 NUL-separated flag/value tokens, <=32 KiB. Operation
   IDs: 1 RHS, 2 integrate, 3 equilibrium, 4 linearization, 5 equilibrium
   branch report, 6 automatic and finite-difference Jacobians, 7 periodic orbit
   shooting and Floquet multipliers, 8 periodic-orbit continuation, 9 structured
   science. OR resource mode with 256 when creating a model to prepare its register RHS evaluator.
   The immutable handle and configured/forked experiments reuse that plan.
   Operation 9 accepts --analysis spectrum|phase-response|phase-interaction|
   phase-drift|hopf|hopf-orbit|mimo|section|periodic-multiple|periodic-collocation|
   periodic-double|periodic-restart|study|convergence|statistics|phase-amplitude|isochrons followed by the same options as the named CLI command.
   Block 0 contains the full JSON report, block 1 its primary coordinate, block 2 the
   remaining primary numerical columns in row-major order, block 4 the column names. */
int32_t xpr_call(uint64_t request, uint32_t operation, const uint8_t *options, size_t length);
/* Signals cancellation for integration and scientific operations (2, 7, 8, 9).
   Their prepared tickets may be pre-cancelled. */
int32_t xpr_cancel(uint64_t request);
/* Up to eight large numerical operations run concurrently. All completed request
   output buffers share 128 MiB; release tickets after copying their outputs.
   0 success, 1 valid partial trajectory or analysis, -1 diagnostic, -2 stale/wrong/pending. */
int32_t xpr_status(uint64_t handle);
/* Required size in BYTES, -1 on invalid handle/block. Null destination or
   insufficient capacity is a size query and writes nothing. Block 0 is UTF-8
   metadata without a NUL terminator. Blocks 1,2,3 are native binary64 time,
   row-major state, row-major auxiliary. RHS uses block 1. Input buffers must
   be valid, initialized and immutable for the synchronous call. Output buffers must be writable and owned
   by the caller for the duration of a call. Model block 4 contains NUL-terminated
   ASCII output column names, in returned order. For periodic operations request block 0
   is the full JSON scientific report. Request block 4 names the plotted table:
   block 1 holds time or branch parameter, block 2 holds each remaining column
   in row-major order. Block 3 is empty. Block 5 summarizes the periodic result in UTF-8. No returned bytes borrow Rust storage. */
ptrdiff_t xpr_copy(uint64_t handle, uint32_t block, uint8_t *destination, size_t capacity);
/* Idempotent. Running calls and copies retain ownership until they return.
   Released numeric IDs are never reassigned. At most 1024 handles are live. */
int32_t xpr_release(uint64_t handle);
#ifdef __cplusplus
}
#endif
#endif
