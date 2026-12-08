#include "cv2.h"

#include "flags.h"
#include "my_rhs.h"
#include "ggets.h"
#include <stdio.h>
#include <math.h>
#include <string.h>
#include "llnltyps.h" /* definitions of types real (set to double) and     */
                      /* integer (set to int), and the constant FALSE      */
#include "cvode.h"    /* prototypes for CVodeMalloc, CVode, and CVodeFree, */
                      /* constants OPT_SIZE, BDF, NEWTON, SV, SUCCESS,     */
                      /* NST, NFE, NSETUPS, NNI, NCFN, NETF                */
#include "cvdense.h"  /* prototype for CVDense, constant DENSE_NJE         */

#include "vector.h"   /* definitions of type N_Vector and macro N_VIth,    */
                      /* prototypes for N_VNew, N_VFree                    */
#include "dense.h"    /* definitions of type DenseMat, macro DENSE_ELEM    */
#include "cvband.h"
#include "band.h"
double cv_ropt[OPT_SIZE];
  int cv_iopt[OPT_SIZE];
extern int cv_bandflag,cv_bandupper,cv_bandlower;
static void cvf();
void *cvode_mem;
N_Vector ycv;
extern int NFlags;
extern double TOLER,ATOLER;
static int start_cv(double *y, double t, int n, double *rtol, double *atol)
{
 int i;
 if (!isfinite(*rtol) || !isfinite(*atol) || *rtol < 0 || *atol < 0)
   return ILL_INPUT;
 /* CVODE weights each component by 1/(rtol*abs(y[i]) + atol). */
 for (i=0;i<n;i++) {
   double weight=*rtol*fabs(y[i]) + *atol;
   if (!isfinite(weight) || weight<=0) return ILL_INPUT;
 }
 ycv=N_VNew(n,NULL);
 if (!ycv) return CVODE_NO_MEM;
 for(i=0;i<n;i++) ycv->data[i]=y[i];
 cvode_mem=CVodeMalloc(n, cvf, t, ycv, BDF, NEWTON, SS, rtol, atol,
                       NULL, NULL, FALSE, cv_iopt, cv_ropt, NULL);
 if (!cvode_mem) return CVODE_NO_MEM;
 if(cv_bandflag==1)
   CVBand(cvode_mem,cv_bandupper,cv_bandlower,NULL,NULL);
 else
   CVDense(cvode_mem, NULL, NULL);
 return SUCCESS;
}

void end_cv()
{
  /* XPP Lab fix: integrate() calls end_cv() when dt is below dtmin,
     before CVODE was ever started, and N_VFree(NULL) crashed. Skip what
     was not allocated, and forget what is freed so that a second call
     cannot free it twice. */
  if(ycv!=NULL)N_VFree(ycv);
  CVodeFree(cvode_mem);
  ycv=NULL;
  cvode_mem=NULL;
}
 
static void cvf(n,t,y,ydot,fdata)
     void *fdata;
     double t;
     int n;
     N_Vector y,ydot;
{
  my_rhs(t,y->data,ydot->data,n);
  
}
     
 
const char *cvode_error_text(int kflag, char message[192])
{
 switch(kflag){
 case CVODE_NO_MEM: return "CVODE memory allocation failed";
 case ILL_INPUT: return "CVODE invalid input (tolerances must be finite and nonnegative; each initial error weight must be finite and positive)";
 case TOO_MUCH_WORK: return "CVODE exceeded the internal step limit; try a smaller output DT";
 case TOO_MUCH_ACC:
   snprintf(message,192,"CVODE requested accuracy exceeds working precision; try TOL=%.9g ATOL=%.9g",
            TOLER*cv_ropt[TOLSF],ATOLER*cv_ropt[TOLSF]);
   return message;
 case ERR_FAILURE: return "CVODE repeated local error test failures";
 case CONV_FAILURE: return "CVODE repeated nonlinear convergence failures";
 case -7: return "CVODE linear solver setup failed";
 case -8: return "CVODE linear solve failed";
 case -9: return "CVODE exceeded the event restart limit";
 default: return "CVODE integration failed";
 }
}

void cvode_err_msg(int kflag)
{
 char text[192], message[192];
 snprintf(message,sizeof message,"%s",cvode_error_text(kflag,text));
 err_msg(message);
}

int cvode(int *command,double *y,double *t,int n,double tout,int *kflag,
          double *rtol,double *atol)
{
 /* XPP Lab fix: all callers supply public TOL, ATOL. Select the historical binding once,
    before either the direct step or the event/restart loop. */
 if (CvodeLegacyTolerances == 1) {
   double *previous_rtol=rtol;
   rtol=atol;
   atol=previous_rtol;
 }
 if (CvodeLegacyTolerances < 0) { *kflag=ILL_INPUT; return -1; }
 if (*command==1 && *rtol!=*atol)
   plintf("CVODE %s tolerances: relative=%.9g absolute=%.9g (CVODEOLD=%d)\n",
          CvodeLegacyTolerances ? "historical" : "corrected", *rtol,*atol,CvodeLegacyTolerances);
 if(NFlags==0)
   return ccvode(command,y,t,n,tout,kflag,rtol,atol);
 if (one_flag_step_cvode(command,y,t,n,tout,kflag,rtol,atol)==1) *kflag=-9;
 return *kflag<0 ? -1 : 0;
}

int ccvode(int *command,double *y,double *t,int n,double tout,int *kflag,
           double *rtol,double *atol)
{
 int i;
 *kflag=SUCCESS;
 if (*command==2) { end_cv(); return 1; }
 if (*command==1) *kflag=start_cv(y,*t,n,rtol,atol);
 if (*kflag==SUCCESS) *kflag=CVode(cvode_mem,tout,ycv,t,NORMAL);
 if (*kflag!=SUCCESS) {
   end_cv();
   *command=1;
   return -1;
 }
 *command=0;
 for(i=0;i<n;i++) y[i]=ycv->data[i];
 return 0;
}
