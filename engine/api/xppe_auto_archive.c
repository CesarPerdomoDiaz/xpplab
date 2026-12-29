/* XPPAUT stores the continuation equations in the model and the restart
   vectors after the diagram. A matching set of names does not imply the
   same model. Keep the extra checks in an optional trailing comment so
   XPPAUT and older XPP Lab readers can still use the numerical records. */
#include "xppe_auto_archive.h"
#include "xppe_auto_rules.h"
#include "autlim.h"
#include "xpplim.h"

extern int NODE, NUPAR, NLINES, METHOD;
extern char *save_eqn[];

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

/* Seek to the restart stream, without changing any AUTO globals. Check
   the bounded slot array, the settings, the stored row indices and every
   numeric field. Old spectra can contain NaNs at unmeasured points. */
static int check_diagram(FILE *fp, xppe_restart_settings *r, int *slots) {
  int npar, slot[8], n, v;
  double d;
  if (NODE <= 0 || NODE > NAUTO || fscanf(fp, "%d", &npar) != 1 ||
      npar <= 0 || npar > 8) return 0;
  *slots = npar;
  for (int i = 0; i < npar; ++i) {
    if (fscanf(fp, "%d", &slot[i]) != 1 || slot[i] < 0 || slot[i] >= MAXPAR) return 0;
    for (int k = 0; k < i; ++k)
      if (slot[i] == slot[k]) return 0;
    if (slot[i] >= NUPAR) r->missing_slots = 1;
  }
  if (fscanf(fp, "%d", &n) != 1 || n < 0 || n > 9) return 0;
  for (int i = 0; i < 9; ++i)
    if (fscanf(fp, "%lf %d", &d, &v) != 2 || !isfinite(d)) return 0;
  const char *counts[] = {"NTST", "NMAX", "NPR"};
  const char *limits[] = {"DS", "DSMIN", "DSMAX", "PARMIN", "PARMAX", "NORMMIN", "NORMMAX"};
  const char *corrector[] = {"IAD", "MXBF", "IID", "ITMX", "ITNW", "NWTN", "IADS"};
  for (int i = 0; i < 3; ++i)
    if (fscanf(fp, "%d", &v) != 1 || xppe_auto_setting_issue(counts[i], v, 1)) return 0;
  for (int i = 0; i < 7; ++i)
    if (fscanf(fp, "%lf", &d) != 1 || xppe_auto_setting_issue(limits[i], d, 0)) return 0;
  for (int i = 0; i < 7; ++i)
    if (fscanf(fp, "%d", &v) != 1 || xppe_auto_setting_issue(corrector[i], v, 1)) return 0;
  for (int i = 0; i < 4; ++i)
    if (fscanf(fp, "%lf", &d) != 1) return 0;
  for (int i = 0; i < 2; ++i)
    if (fscanf(fp, "%d", &v) != 1) return 0;
  if (fscanf(fp, "%d", &n) != 1 || n < 1 || n == INT_MAX) return 0;
  for (int i = 0; i <= n; ++i) {
    int row[12];
    for (int j = 0; j < 12; ++j)
      if (fscanf(fp, "%d", &row[j]) != 1) return 0;
    if (row[5] != i || row[7] < 0 || row[7] >= npar) return 0;
    for (int j = 0; j < 10 + 6 * NODE; ++j)
      if (fscanf(fp, "%lf", &d) != 1) return 0;
  }
  return 1;
}

/* XPPAUT removes blank lines as it copies the restart data. */
static int payload(FILE *fp, xppe_restart_settings *r, int npar, fingerprint *hash,
                   char *why, size_t size) {
  char line[4096];
  fingerprint source = 0, expected = 0;
  *hash = BASIS;
  r->empty = 1;
  while (fgets(line, sizeof line, fp)) {
    if (!strncmp(line, XPPE_RESTART_RECORD, sizeof XPPE_RESTART_RECORD - 1)) {
      char extra;
      if (r->present ||
          sscanf(line, XPPE_RESTART_RECORD " 1 %16llx %16llx %d %d %d %d %d %lf %lf %lf %c",
                 &source, &expected, &r->first, &r->second, &r->ips, &r->ncol, &r->suppbp,
                 &r->epsl, &r->epsu, &r->epss, &extra) != 10 ||
          r->first < 0 || r->first >= npar || r->second < 0 || r->second >= 8 ||
          (r->ips != -1 && r->ips != 1 && r->ips != 2 && r->ips != 4 && r->ips != 9) ||
          xppe_auto_setting_issue("NCOL", r->ncol, 1) ||
          xppe_auto_setting_issue("EPSL", r->epsl, 0) ||
          xppe_auto_setting_issue("EPSU", r->epsu, 0) ||
          xppe_auto_setting_issue("EPSS", r->epss, 0)) {
        snprintf(why, size, "invalid saved AUTO restart settings");
        return 0;
      }
      r->present = 1;
    } else if (line[0] != '#' && line[strspn(line, " \t\r\n")]) {
      *hash = line_hash(*hash, line);
      r->empty = 0;
    }
  }
  if (ferror(fp)) return 0;
  if (!r->present) return 1;
  if (source != source_hash() || r->missing_slots) {
    snprintf(why, size, "the model source or map type differs from the saved AUTO problem");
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
  int ok = check_diagram(fp, data, &npar) && (data->start = ftell(fp)) >= 0 &&
           payload(fp, data, npar, &hash, why, size);
  rewind(fp);
  return ok;
}

int xppe_write_restart_record(FILE *fp, long start, const xppe_restart_settings *data) {
  xppe_restart_settings check = {0};
  fingerprint hash;
  char why[128];
  if (start < 0 || fflush(fp) || fseek(fp, start, SEEK_SET) ||
      !payload(fp, &check, 8, &hash, why, sizeof why) ||
      check.empty || check.present || fseek(fp, 0, SEEK_END)) return 0;
  /* A legacy diagram without source evidence stays unverified on re-save. */
  if (!data->present) return 1;
  return fprintf(fp, "\n" XPPE_RESTART_RECORD " 1 %016llx %016llx %d %d %d %d %d %.17g %.17g %.17g\n",
                 source_hash(), hash, data->first, data->second, data->ips, data->ncol,
                 data->suppbp, data->epsl, data->epsu, data->epss) > 0;
}
