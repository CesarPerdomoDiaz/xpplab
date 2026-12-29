/* Application metadata that XPPAUT's native diagram header does not store. */
#ifndef XPPE_AUTO_ARCHIVE_H
#define XPPE_AUTO_ARCHIVE_H
#include <stdio.h>
#include "xpplim.h"

#define XPPE_RESTART_RECORD "# XPP Lab restart:"
#define XPPE_VARIATIONAL_RECORD "# XPP Lab variational:"
int xppe_read_variational(const char *line, double *out);

/* XPPAUT stores at most eight parameter values per point. Extra model
   parameters are constant within a run, but can change between runs. */
typedef struct xppe_fixed_run {
  struct xppe_fixed_run *next;
  int start, count;
  struct {
    int index;
    double value;
  } entries[];
} xppe_fixed_run;

typedef struct {
  int count;
  xppe_fixed_run *head, *tail;
} xppe_fixed_history;

xppe_fixed_run *xppe_capture_fixed(int start, const int *slots, int npar);
void xppe_append_fixed(xppe_fixed_history *h, xppe_fixed_run *p);
void xppe_free_fixed(xppe_fixed_history *h);
void xppe_auto_clear_fixed(void);
const xppe_fixed_run *xppe_fixed_at(const xppe_fixed_history *h, int row);
int xppe_same_fixed(const xppe_fixed_run *p, char *why, size_t size);

typedef struct {
  long start;
  size_t restart_lines;
  int slots[8], rows, runs;
  xppe_fixed_history fixed;
  int present, missing_slots, empty;
  int ncol, suppbp, first, second, ips;
  double epsl, epsu, epss;
} xppe_restart_settings;

/* Read the complete diagram before releasing the one that is open. */
int xppe_check_archive(FILE *fp, xppe_restart_settings *data, char *why, size_t size);
/* Attach the source and restart fingerprints to the native stream. */
int xppe_write_restart_record(FILE *fp, const xppe_restart_settings *data);
#endif
