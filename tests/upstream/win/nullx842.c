/* Additional stock X11 drawing, title and keyboard calls. They are outside
 * the -silent path. Fail if a future batch run ever starts using one. */
#include <X11/Xlib.h>
#include <stdio.h>
#include <stdlib.h>

static void unexpected(const char *name) {
    fprintf(stderr, "Unexpected X11 call in stock batch qualification: %s\n", name);
    abort();
}

int XDrawLines(Display *d, Drawable a, GC gc, XPoint *p, int n, int mode) {
    unexpected("XDrawLines"); return 0;
}
int XDrawSegments(Display *d, Drawable a, GC gc, XSegment *s, int n) {
    unexpected("XDrawSegments"); return 0;
}
int XFillPolygon(Display *d, Drawable a, GC gc, XPoint *p, int n, int shape, int mode) {
    unexpected("XFillPolygon"); return 0;
}
Status XGetGCValues(Display *d, GC gc, unsigned long mask, XGCValues *values) {
    unexpected("XGetGCValues"); return 0;
}
KeySym XLookupKeysym(XKeyEvent *event, int index) {
    unexpected("XLookupKeysym"); return 0;
}
int XQueryColor(Display *d, Colormap map, XColor *color) {
    unexpected("XQueryColor"); return 0;
}
int XStoreName(Display *d, Window w, const char *name) {
    unexpected("XStoreName"); return 0;
}
