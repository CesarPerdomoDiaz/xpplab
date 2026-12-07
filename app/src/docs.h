/* The manual and reference pages, plus the release history, are embedded. */
#ifndef XPPS_DOCS_H
#define XPPS_DOCS_H

#include <stddef.h>
#include <stdbool.h>

typedef struct {
  const char *name; /* file name without .md */
  const char *dir;  /* web folder, empty for a top-level page */
  const char *text; /* Markdown */
} doc_page;

extern const doc_page doc_pages[]; /* ends with {0, 0} */

const doc_page *docs_find(const char *name);
/* The page title (its first "# " heading) copied into buf. */
const char *docs_title(const doc_page *p, char *buf, int len);
int docs_count(void);
/* The page names, separated by commas, copied into buf. */
bool docs_is_chapter(const doc_page *page);
void docs_names(char *buf, size_t len, bool chapters_only);

#endif
