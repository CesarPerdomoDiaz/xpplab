/* Private reader for the native diagram and AUTO fort.8 stream. Validate
   the complete set of labelled restart records before handing anything to
   the upstream reader, which assumes all numeric fields are present.
   Included only by xppe_auto_archive.c, after the fingerprint helpers. */
#ifndef XPPE_AUTO_RECORDS_H
#define XPPE_AUTO_RECORDS_H

#include <errno.h>
#include <stdint.h>

typedef struct {
  int label, branch, number, type, seen;
} ArchiveLabel;

typedef struct {
  int width, repetitions, integers;
} RestartBlock;

typedef struct {
  fingerprint diagram, last;
  ArchiveLabel *labels;
  size_t count, capacity, complete;
  RestartBlock blocks[5];
  int block, nblocks, column, npar, remaining;
} ArchiveReader;

static int read_integer(FILE *fp, ArchiveReader *a, int *out) {
  char text[96], *end;
  if (fscanf(fp, "%95s", text) != 1) return 0;
  errno = 0;
  long v = strtol(text, &end, 10);
  if (errno || *end || v < INT_MIN || v > INT_MAX) return 0;
  *out = (int)v;
  a->diagram = line_hash(a->diagram, text);
  return 1;
}

static int read_number(FILE *fp, ArchiveReader *a, double *out) {
  char text[96], *end;
  if (fscanf(fp, "%95s", text) != 1) return 0;
  *out = strtod(text, &end);
  /* The upstream fscanf reader recognizes nan, but may leave a
     parenthesized payload for the next field. Reject that ambiguity. */
  if (*end || strchr(text, '(')) return 0;
  if (a) a->diagram = line_hash(a->diagram, text);
  return 1;
}

static int compare_label(const void *p, const void *q) {
  int x = ((const ArchiveLabel *)p)->label, y = ((const ArchiveLabel *)q)->label;
  return (x > y) - (x < y);
}

static int remember_label(ArchiveReader *a, const int row[12]) {
  if (!row[4]) return 1;
  if (a->count >= a->capacity) {
    if (a->capacity >= SIZE_MAX / 2 / sizeof *a->labels) return 0;
    size_t size = a->capacity ? 2 * a->capacity : 16;
    ArchiveLabel *p = realloc(a->labels, size * sizeof *p);
    if (!p) return 0;
    a->labels = p;
    a->capacity = size;
  }
  a->labels[a->count++] = (ArchiveLabel){row[4], abs(row[1]), abs(row[2]) % 10000, row[3], 0};
  return 1;
}

/* The columns are written by wrtae8 and wrtbv8 in autlib1.c. The latter
   includes an entire orbit, free indices, directions, and a tangent at
   each node. A valid algebraic record has no mesh or tangent block. */
static int restart_header(ArchiveReader *a, const char *line) {
  int h[12];
  for (int j = 0; j < 12; ++j) {
    char *end;
    errno = 0;
    long v = strtol(line, &end, 10);
    if (errno || line == end || v <= INT_MIN || v > INT_MAX) return 0;
    h[j] = (int)v;
    line = end;
  }
  if (line[strspn(line, " \t\r\n")] || !a->count) return 0;
  ArchiveLabel key = {.label = h[3]};
  ArchiveLabel *p = bsearch(&key, a->labels, a->count, sizeof *a->labels, compare_label);
  if (!p || p->seen || p->branch != abs(h[0]) || p->number != abs(h[1]) || p->type != h[2])
    return 0;
  int nfpr = h[4], ntpl = h[6], nar = h[7], rows = h[8], ntst = h[9], ncol = h[10], npar = h[11];
  if (npar <= 0 || npar > 36 || nfpr < 1 || nfpr > npar ||
      nar < NODE + 1 || nar > N3AUTO + 1 || rows <= 0 ||
      ntst < 0 || (ntst ? ncol < 2 || ncol > 7 : ncol != 0) ||
      ntpl != (long long)ntst * ncol + 1) return 0;
  a->npar = npar;
  a->column = a->block = a->nblocks = 0;
  a->blocks[a->nblocks++] = (RestartBlock){nar, ntpl, 0};
  if (ntst) {
    a->blocks[a->nblocks++] = (RestartBlock){nfpr, 1, 1};
    a->blocks[a->nblocks++] = (RestartBlock){nfpr, 1, 0};
    a->blocks[a->nblocks++] = (RestartBlock){nar - 1, ntpl, 0};
  }
  a->blocks[a->nblocks++] = (RestartBlock){npar, 1, 0};
  long long lines = 0;
  for (int j = 0; j < a->nblocks; ++j) {
    const RestartBlock *b = &a->blocks[j];
    lines += (long long)b->repetitions * (b->integers ? 1 : (b->width + 6) / 7);
  }
  if (lines != rows) return 0;
  a->remaining = rows;
  p->seen = 1;
  return 1;
}

static int restart_line(ArchiveReader *a, const char *line) {
  if (!a->remaining) {
    /* Older XPP Lab and XPPAUT versions could append the very last
       numeric line on a failed read at EOF. Never copy such a trailer
       back into a new restart file. */
    if (a->complete && a->complete == a->count && line_hash(BASIS, line) == a->last)
      return 2;
    return restart_header(a, line);
  }
  /* AUTO skips to the next physical line at the end of each orbit
     sample. The right total count on misplaced lines is not sufficient. */
  if (a->block >= a->nblocks) return 0;
  RestartBlock *b = &a->blocks[a->block];
  int fields = b->width - a->column;
  if (!b->integers && fields > 7) fields = 7;
  const char *s = line;
  for (int j = 0; j < fields; ++j) {
    char *end;
    if (b->integers) {
      errno = 0;
      long v = strtol(s, &end, 10);
      if (errno || v < 0 || v >= a->npar) return 0;
    } else {
      double v = strtod(s, &end);
      if (!isfinite(v)) return 0;
    }
    if (end == s || !strchr(" \t\r\n", *end)) return 0;
    s = end;
  }
  if (s[strspn(s, " \t\r\n")]) return 0;
  a->column += fields;
  if (a->column == b->width) {
    a->column = 0;
    if (!--b->repetitions) ++a->block;
  }
  if (!--a->remaining) {
    if (a->block != a->nblocks) return 0;
    ++a->complete;
    a->last = line_hash(BASIS, line);
  }
  return 1;
}

#endif
