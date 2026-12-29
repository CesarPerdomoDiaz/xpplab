/* XPPAUT stores the continuation equations in the model and the restart
   vectors after the diagram. A matching set of names does not imply the
   same model. Keep the extra checks in an optional trailing comment so
   XPPAUT and older XPP Lab readers can still use the numerical records. */
#include <float.h>
#include <stdlib.h>
#include "xppe_auto_archive.h"
#include "xppe_auto_rules.h"
#include "autlim.h"
#include "xpplim.h"
#include "xppe.h"
#include "auto_nox.h"

extern DIAGRAM *bifd;

extern int NODE, NUPAR, NLINES, METHOD;
extern char *save_eqn[], upar_names[MAXPAR][11];
int get_val(char *name, double *value);

#define FIXED_RECORD "# XPP Lab fixed:"

static int in_slots(const int *slots, int npar, int index) {
  for (int j = 0; j < npar; ++j)
    if (slots[j] == index) return 1;
  return 0;
}

static xppe_fixed_run *new_run(int start, int npar) {
  if (NUPAR > MAXPAR || npar < 0 || npar > 8 || NUPAR <= npar) return NULL;
  xppe_fixed_run *p = calloc(1, sizeof *p + (size_t)(NUPAR - npar) * sizeof p->entries[0]);
  if (p) p->start = start;
  return p;
}

xppe_fixed_run *xppe_capture_fixed(int start, const int *slots, int npar) {
  xppe_fixed_run *p = new_run(start, npar);
  if (!p) return NULL;
  for (int i = 0; i < NUPAR; ++i) {
    if (in_slots(slots, npar, i)) continue;
    int j = p->count;
    if (j >= NUPAR - npar || !get_val(upar_names[i], &p->entries[j].value) ||
        !isfinite(p->entries[j].value)) {
      free(p);
      return NULL;
    }
    p->entries[j].index = i;
    ++p->count;
  }
  return p;
}

void xppe_append_fixed(xppe_fixed_history *h, xppe_fixed_run *p) {
  if (!p) return;
  if (h->tail) h->tail->next = p;
  else h->head = p;
  h->tail = p;
  ++h->count;
}

void xppe_free_fixed(xppe_fixed_history *h) {
  while (h->head) {
    xppe_fixed_run *p = h->head;
    h->head = p->next;
    free(p);
  }
  h->count = 0;
  h->tail = NULL;
}

const xppe_fixed_run *xppe_fixed_at(const xppe_fixed_history *h, int row) {
  const xppe_fixed_run *p = h->head;
  while (p && p->next && p->next->start <= row) p = p->next;
  return p && p->start <= row ? p : NULL;
}

int xppe_same_fixed(const xppe_fixed_run *p, char *why, size_t size) {
  if (!p) return 1;
  for (int j = 0; j < p->count; ++j) {
    int i = p->entries[j].index;
    double v, saved = p->entries[j].value;
    if (!get_val(upar_names[i], &v) || v != saved ||
        (v == 0. && !!signbit(v) != !!signbit(saved))) {
      snprintf(why, size, "AUTO requires %s=%.17g outside the diagram's parameter slots "
               "at this point. Restore this value before continuing", upar_names[i], saved);
      return 0;
    }
  }
  return 1;
}

static int read_fixed(xppe_restart_settings *r, int npar, const char *line) {
  int i, start;
  double v;
  char name[11], extra;
  if (!r->present || NUPAR > MAXPAR || NUPAR <= npar ||
      sscanf(line, FIXED_RECORD " %d %d %10s %lf %c", &start, &i, name, &v, &extra) != 4 ||
      i < 0 || i >= NUPAR || in_slots(r->slots, npar, i) || strcmp(name, upar_names[i]) ||
      !isfinite(v) || start < 0 || start >= r->rows) return 0;
  xppe_fixed_run *p = r->fixed.tail;
  if (!p || p->start != start) {
    if (r->fixed.count >= r->runs ||
        (p ? start <= p->start || p->count != NUPAR - npar : start != 0)) return 0;
    p = new_run(start, npar);
    if (!p) return 0;
    xppe_append_fixed(&r->fixed, p);
  }
  int j = p->count;
  if (j >= NUPAR - npar || (j && i <= p->entries[j-1].index)) return 0;
  p->entries[j].index = i;
  p->entries[j].value = v;
  ++p->count;
  return 1;
}

/* These FNV-1a fingerprints detect accidental substitution. They do not
   authenticate a file. Ignore DOS vs Unix line endings and the trailing
   spaces that XPPAUT's strip_saveqn leaves on its in-memory input. */
typedef unsigned long long fingerprint;
#define BASIS 14695981039346656037ULL
#define PRIME 1099511628211ULL

static fingerprint line_hash(fingerprint h, const char *line) {
  size_t n = strlen(line);
  while (n && (unsigned char)line[n - 1] <= ' ') --n;
  for (size_t j = 0; j < n; ++j) h = (h ^ (unsigned char)line[j]) * PRIME;
  return (h ^ '\n') * PRIME;
}

static fingerprint source_hash(void) {
  fingerprint h = line_hash(BASIS, METHOD == 0 ? "map" : "flow");
  for (int i = 0; i < NLINES; ++i) h = line_hash(h, save_eqn[i]);
  return h;
}

#include "xppe_auto_records.h"

/* Use a fixed byte order for the extra settings. They are encoded to
   binary64 by the reader, including signed zeros in fixed parameters. */
static fingerprint number_hash(fingerprint h, double value) {
  uint64_t bits;
  memcpy(&bits, &value, sizeof bits);
  for (int j = 0; j < 8; ++j, bits >>= 8) h = (h ^ (bits & 255)) * PRIME;
  return h;
}

static fingerprint settings_hash(fingerprint h, const xppe_restart_settings *r) {
  const double settings[] = {r->first, r->second, r->ips, r->ncol, r->suppbp,
                             r->epsl, r->epsu, r->epss, r->fixed.count};
  for (size_t j = 0; j < sizeof settings / sizeof *settings; ++j)
    h = number_hash(h, settings[j]);
  for (const xppe_fixed_run *p = r->fixed.head; p; p = p->next) {
    h = number_hash(h, p->start);
    for (int j = 0; j < p->count; ++j) {
      h = number_hash(h, p->entries[j].index);
      h = number_hash(h, p->entries[j].value);
    }
  }
  return h;
}

/* Seek to the restart stream, without changing any AUTO globals. Check
   the bounded slot array, the settings, the stored row indices and every
   numeric field. Old spectra can contain NaNs at unmeasured points. */
static int check_diagram(FILE *fp, xppe_restart_settings *r, int *slots, ArchiveReader *a) {
  int npar, *slot = r->slots, n, v;
  double d;
  a->diagram = BASIS;
  if (NODE <= 0 || NODE > NAUTO || !read_integer(fp, a, &npar) ||
      npar <= 0 || npar > 8) return 0;
  *slots = npar;
  for (int i = 0; i < npar; ++i) {
    if (!read_integer(fp, a, &slot[i]) || slot[i] < 0 || slot[i] >= MAXPAR) return 0;
    for (int k = 0; k < i; ++k)
      if (slot[i] == slot[k]) return 0;
    if (slot[i] >= NUPAR) r->missing_slots = 1;
  }
  if (!read_integer(fp, a, &n) || n < 0 || n > 9) return 0;
  for (int i = 0; i < 9; ++i)
    if (!read_number(fp, a, &d) || !read_integer(fp, a, &v) || !isfinite(d) ||
        (i < n && v != 10 && (v < 0 || v >= npar))) return 0;
  const char *counts[] = {"NTST", "NMAX", "NPR"};
  const char *limits[] = {"DS", "DSMIN", "DSMAX", "PARMIN", "PARMAX", "NORMMIN", "NORMMAX"};
  const char *corrector[] = {"IAD", "MXBF", "IID", "ITMX", "ITNW", "NWTN", "IADS"};
  for (int i = 0; i < 3; ++i)
    if (!read_integer(fp, a, &v) || xppe_auto_setting_issue(counts[i], v, 1)) return 0;
  for (int i = 0; i < 7; ++i)
    if (!read_number(fp, a, &d) || xppe_auto_setting_issue(limits[i], d, 0)) return 0;
  for (int i = 0; i < 7; ++i)
    if (!read_integer(fp, a, &v) || xppe_auto_setting_issue(corrector[i], v, 1)) return 0;
  for (int i = 0; i < 4; ++i)
    if (!read_number(fp, a, &d)) return 0;
  for (int i = 0; i < 2; ++i)
    if (!read_integer(fp, a, &v)) return 0;
  if (!read_integer(fp, a, &n) || n < 1 || n == INT_MAX) return 0;
  r->rows = n + 1;
  for (int i = 0; i <= n; ++i) {
    int row[12];
    for (int j = 0; j < 12; ++j)
      if (!read_integer(fp, a, &row[j])) return 0;
    if (row[1] == INT_MIN || row[2] == INT_MIN || row[3] == INT_MIN ||
        row[5] != i || row[7] < 0 || row[7] >= npar ||
        /* During a periodic-fold start AUTO uses its internal continuation
           variable 12 here, before switching to the model's second axis. */
        (row[11] && (row[8] < 0 || row[8] >= 36))) return 0;
    if (!remember_label(a, row)) return 0;
    for (int j = 0; j < 10 + 6 * NODE; ++j) {
      /* XPPAUT never measures the initial spectrum. Old writers left
         stale values here and the loader deliberately discards them. */
      int unmeasured = abs(row[2]) == 1 && j >= 10 && (j - 10) % 6 >= 4;
      if (!read_number(fp, unmeasured ? NULL : a, &d)) return 0;
    }
  }
  if (a->count > 1) qsort(a->labels, a->count, sizeof *a->labels, compare_label);
  return 1;
}

/* The extra data belong to rows, not labels. An ordinary unlabelled
   point has no restart record from which to reconstruct this check. */
int xppe_read_variational(const char *line, double *out) {
  const char *s = line + strlen(XPPE_VARIATIONAL_RECORD);
  char *end;
  if (NODE < 2 || NODE > 8) return -1;
  errno = 0;
  long row = strtol(s, &end, 10);
  if (s == end || errno || row < 0 || row > INT_MAX) return -1;
  for (int i = 0; i < XPPE_VAR_COUNT; ++i) {
    s = end;
    if (*s != ' ' && *s != '\t') return -1;
    out[i] = strtod(s, &end);
    if (s == end || !isfinite(out[i]) || out[i] < 0.) return -1;
  }
  if (end[strspn(end, " \t\r\n")] || out[XPPE_VAR_DETERMINANT] > 1. ||
      out[XPPE_VAR_CLEARANCE] > 1. || out[XPPE_VAR_BAND] < 8.*sqrt(DBL_EPSILON) ||
      out[XPPE_VAR_OUTSIDE] >= NODE || trunc(out[XPPE_VAR_OUTSIDE]) != out[XPPE_VAR_OUTSIDE] ||
      out[XPPE_VAR_EVALUATIONS] < 1. || out[XPPE_VAR_EVALUATIONS] > 60000. ||
      trunc(out[XPPE_VAR_EVALUATIONS]) != out[XPPE_VAR_EVALUATIONS]) return -1;
  return (int)row;
}

static fingerprint variation_hash(fingerprint h, int row, const double *v) {
  h = number_hash(h, row);
  for (int j = 0; j < XPPE_VAR_COUNT; ++j) h = number_hash(h, v[j]);
  return h;
}

/* XPPAUT removes blank lines as it copies the restart data. */
static int payload(FILE *fp, xppe_restart_settings *r, int npar, fingerprint *hash,
                   ArchiveReader *a, char *why, size_t size) {
  char line[4096];
  fingerprint source = 0, expected = 0, snapshot = 0;
  int version = 0, last_variation = -1;
  *hash = BASIS;
  r->empty = 1;
  while (fgets(line, sizeof line, fp)) {
    if (!strncmp(line, XPPE_RESTART_RECORD, sizeof XPPE_RESTART_RECORD - 1)) {
      char extra;
      int cut = 0;
      if (r->present ||
          sscanf(line, XPPE_RESTART_RECORD " %d %16llx %16llx %d %d %d %d %d %lf %lf %lf %d%n",
                 &version, &source, &expected, &r->first, &r->second, &r->ips, &r->ncol, &r->suppbp,
                 &r->epsl, &r->epsu, &r->epss, &r->runs, &cut) != 12 || cut <= 0 ||
          (version < 1 || version > 3) ||
          r->runs < 0 || r->runs > r->rows ||
          r->first < 0 || r->first >= npar || r->second < 0 || r->second >= 8 ||
          (r->ips != -1 && r->ips != 1 && r->ips != 2 && r->ips != 4 && r->ips != 9) ||
          xppe_auto_setting_issue("NCOL", r->ncol, 1) ||
          xppe_auto_setting_issue("EPSL", r->epsl, 0) ||
          xppe_auto_setting_issue("EPSU", r->epsu, 0) ||
          xppe_auto_setting_issue("EPSS", r->epss, 0)) {
        snprintf(why, size, "invalid saved AUTO restart settings");
        return 0;
      }
      if ((version >= 2 && sscanf(line + cut, "%16llx %c", &snapshot, &extra) != 1) ||
          (version == 1 && line[cut + strspn(line + cut, " \t\r\n")])) {
        snprintf(why, size, "invalid saved AUTO diagram fingerprint or settings");
        return 0;
      }
      r->present = 1;
    } else if (!strncmp(line, XPPE_VARIATIONAL_RECORD, sizeof XPPE_VARIATIONAL_RECORD - 1)) {
      double v[XPPE_VAR_COUNT];
      int row = xppe_read_variational(line, v);
      if (version != 3 || row <= last_variation || row >= r->rows) {
        snprintf(why, size, "invalid saved AUTO variational check");
        return 0;
      }
      last_variation = row;
      a->diagram = variation_hash(a->diagram, row, v);
    } else if (!strncmp(line, FIXED_RECORD, sizeof FIXED_RECORD - 1)) {
      if (!read_fixed(r, npar, line)) {
        snprintf(why, size, "invalid saved AUTO fixed parameters");
        return 0;
      }
    } else if (line[0] != '#' && line[strspn(line, " \t\r\n")]) {
      int accepted = restart_line(a, line);
      if (!accepted) {
        snprintf(why, size, "invalid or incomplete AUTO restart data");
        return 0;
      }
      if (accepted == 1) ++r->restart_lines;
      *hash = line_hash(*hash, line);
      r->empty = 0;
    }
  }
  if (ferror(fp)) return 0;
  if (a->remaining || (!r->empty && a->complete != a->count)) {
    snprintf(why, size, "incomplete AUTO restart data for the labelled points");
    return 0;
  }
  if (!r->present) return 1;
  if (source != source_hash() || r->missing_slots) {
    snprintf(why, size, "the model source or map type differs from the saved AUTO problem");
    return 0;
  }
  if ((NUPAR > npar) != (r->runs > 0) || r->fixed.count != r->runs ||
      (r->fixed.tail && r->fixed.tail->count != NUPAR - npar)) {
    snprintf(why, size, "incomplete saved AUTO fixed parameters");
    return 0;
  }
  if ((version == 3 && last_variation < 0) ||
      (version >= 2 && snapshot != settings_hash(a->diagram, r))) {
    snprintf(why, size, "the saved AUTO diagram, settings or fixed parameters have changed");
    return 0;
  }
  if (r->empty || *hash != expected) {
    snprintf(why, size, "the saved AUTO restart data are missing or changed");
    return 0;
  }
  return 1;
}

int xppe_check_archive(FILE *fp, xppe_restart_settings *data, char *why, size_t size) {
  int npar;
  fingerprint hash;
  memset(data, 0, sizeof *data);
  snprintf(why, size, "incomplete or invalid AUTO diagram or settings");
  rewind(fp);
  ArchiveReader a = {0};
  int ok = check_diagram(fp, data, &npar, &a) && (data->start = ftell(fp)) >= 0 &&
           payload(fp, data, npar, &hash, &a, why, size);
  free(a.labels);
  if (!ok) xppe_free_fixed(&data->fixed);
  rewind(fp);
  return ok;
}

int xppe_write_restart_record(FILE *fp, const xppe_restart_settings *data) {
  xppe_restart_settings check = {0};
  ArchiveReader a = {0};
  fingerprint hash;
  int npar;
  char why[128], record[384];
  if (fflush(fp) || fseek(fp, 0, SEEK_SET)) return 0;
  int ok = check_diagram(fp, &check, &npar, &a) &&
           payload(fp, &check, npar, &hash, &a, why, sizeof why) &&
           !check.empty && !check.present && !fseek(fp, 0, SEEK_END);
  free(a.labels);
  xppe_free_fixed(&check.fixed);
  if (!ok) return 0;
  /* A legacy diagram without source evidence stays unverified on re-save. */
  if (!data->present) return 1;
  int version = 2;
  for (const DIAGRAM *d = bifd; d; d = d->next) {
    if (!d->has_variational) continue;
    version = 3;
    a.diagram = variation_hash(a.diagram, d->index, d->variational);
  }
  int n = snprintf(record, sizeof record, XPPE_RESTART_RECORD
                   " %d %016llx %016llx %d %d %d %d %d %.17g %.17g %.17g %d %016llx\n",
                   version, source_hash(), hash, data->first, data->second, data->ips, data->ncol,
                   data->suppbp, data->epsl, data->epsu, data->epss, data->fixed.count,
                   settings_hash(a.diagram, data));
  if (n <= 0 || (size_t)n >= sizeof record || fputc('\n', fp) == EOF || fputs(record, fp) == EOF)
    return 0;
  for (const DIAGRAM *d = bifd; d; d = d->next) {
    if (!d->has_variational) continue;
    if (fprintf(fp, XPPE_VARIATIONAL_RECORD " %d", d->index) < 0) return 0;
    for (int j = 0; j < XPPE_VAR_COUNT; ++j)
      if (fprintf(fp, " %.17g", d->variational[j]) < 0) return 0;
    if (fputc('\n', fp) == EOF) return 0;
  }
  for (const xppe_fixed_run *p = data->fixed.head; p; p = p->next)
    for (int j = 0; j < p->count; ++j) {
      int i = p->entries[j].index;
      n = snprintf(record, sizeof record, FIXED_RECORD " %d %d %s %.17g\n",
                   p->start, i, upar_names[i], p->entries[j].value);
      if (n <= 0 || (size_t)n >= sizeof record || fputs(record, fp) == EOF) return 0;
    }
  return 1;
}
