/* Application metadata that XPPAUT's native diagram header does not store. */
#ifndef XPPE_AUTO_ARCHIVE_H
#define XPPE_AUTO_ARCHIVE_H
#include <stdio.h>

#define XPPE_RESTART_RECORD "# XPP Lab restart:"

typedef struct {
  long start;
  int present, missing_slots, empty;
  int ncol, suppbp, first, second, ips;
  double epsl, epsu, epss;
} xppe_restart_settings;

/* Read the complete diagram before releasing the one that is open. */
int xppe_check_archive(FILE *fp, xppe_restart_settings *data, char *why, size_t size);
/* Attach the source and restart fingerprints to the native stream. */
int xppe_write_restart_record(FILE *fp, long start, const xppe_restart_settings *data);
#endif
