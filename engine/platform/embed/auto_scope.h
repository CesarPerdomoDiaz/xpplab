#ifndef XPPS_AUTO_SCOPE_H
#define XPPS_AUTO_SCOPE_H

/* Internal predicate for the divergence correction on autonomous cycles. */
int xpps_planar_flow_supported(void);
/* Inspection only. No changes to the planar correction's domain. */
int xpps_floquet_flow_supported(void);

#endif
