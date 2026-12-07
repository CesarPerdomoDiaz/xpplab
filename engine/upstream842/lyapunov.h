/* Private adapter for the tagged upstream tangent integrator. */
#ifndef XPPLAB_QR_LYAPUNOV_H
#define XPPLAB_QR_LYAPUNOV_H

enum { QR_MAX_STATES = 32, QR_MAX_INTERVALS = 100000, QR_MAX_ROWS = 1000 };
typedef int (*QRField)(double, double *, double *, int);
typedef void (*QRRecord)(int, double, const double *, double, int);

int xpplab_qr_intervals(double span, double interval);
const char *xpplab_qr_measure(QRField field, int n, int map, double start,
                              const double *initial, double bound, double transient,
                              double duration, double interval, double tolerance,
                              int intervals, int stride, QRRecord record);

#endif
