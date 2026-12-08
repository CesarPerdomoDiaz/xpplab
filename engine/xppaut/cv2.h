#ifndef _cv2_h_
#define _cv2_h_


/* cv2.c */
extern int CvodeLegacyTolerances;
const char *cvode_error_text(int kflag, char message[192]);
void end_cv(void);
void cvode_err_msg(int kflag);
int cvode(int *command, double *y, double *t, int n, double tout, int *kflag, double *rtol, double *atol);
int ccvode(int *command, double *y, double *t, int n, double tout, int *kflag, double *rtol, double *atol);


#endif

