/* X11 event polling in the stock GUI. Batch mode never opens these windows. */
#include <winsock2.h>
#undef MessageBox
#include <X11/Xlib.h>
typedef struct {
    unsigned char error_code, request_code, minor_code;
    XID resourceid;
} XErrorEvent;
typedef int (*XErrorHandler)(Display *, XErrorEvent *);
#define XSetErrorHandler(handler) ((XErrorHandler)0)
#define BadWindow 3
#define BadPixmap 4
#define BadDrawable 9
#define NotifyNormal 0
#define ConnectionNumber(d) 0
