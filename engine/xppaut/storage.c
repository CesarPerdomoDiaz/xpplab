
#include "storage.h"
#include <stdint.h> /* XPP Lab fix: storage size bound */
#include "ggets.h"
#include <stdlib.h> 
#include <stdio.h>
#include "xpplim.h"
float **storage;
double *WORK;
extern int MAXSTOR,storind;
int IWORK[10000];
extern int NODE,NMarkov;
extern int METHOD;

#define BACKEUL 7
#define VOLTERRA 6
#define STIFF 9
#define GEAR 5
#define RB23 13
#define SYMPLECT 14
typedef struct 
{
  int nvec,node;
  double *x;
} XPPVEC;

extern XPPVEC xpv;

void init_alloc_info()
{
  int i;
  xpv.node=NODE+NMarkov;
  xpv.nvec=0; /* this is just for now */
  xpv.x=(double *)malloc((xpv.nvec+xpv.node)*sizeof(double));
  /* plintf(" node=%d nvec=%d \n",xpv.node,xpv.nvec); */
  for(i=xpv.node;i<(xpv.nvec+xpv.node);i++)
    xpv.x[i]=0.0;
}

void alloc_meth()
{
  int nn=xpv.node+xpv.nvec;
  int sz=30*nn;
  switch(METHOD){
  case STIFF:
     sz=2*nn*nn+13*nn+100;
    
     break;
  case GEAR:
    sz=30*nn+nn*nn+100;
    break;
  case BACKEUL:
  case VOLTERRA:
    sz=10*nn+nn*nn+100;
    break;
  case RB23:
    sz=12*nn+100+nn*nn;
    break;
  }
  if(WORK)
    free(WORK);
  WORK=(double *)malloc(sz*sizeof(double));
  /* plintf(" I have allocated %d doubles \n",sz); */
}
    
/* XPP Lab fix: MAXSTOR can be temporarily lowered without discarding
   the current run. Never shrink a live column on a subsequent increase.
   Keep the old pointer if the allocator cannot grow a column. */
static int allocated_rows;

int xpplab_storage_capacity(void)
{
  return allocated_rows;
}

int reallocstor(int ncol,int nrow)
{
  if(nrow<=0 || (size_t)nrow>SIZE_MAX/sizeof(float))return 0;
  if(!storage || nrow<=allocated_rows)return 1;
  for(int i=0;i<ncol;++i){
    float *p=(float *)realloc(storage[i],(size_t)nrow*sizeof(float));
    if(!p){
      err_msg("Cannot allocate sufficient storage");
      return 0;
    }
    storage[i]=p;
  }
  allocated_rows=nrow;
  return 1;
}

void init_stor(nrow,ncol)
int nrow,ncol;
{
 int i;
 /* WORK=(double *)malloc(WORKSIZE*sizeof(double));
    if(WORK!=NULL){ */
WORK=NULL;
 /* XPP Lab fix: validate the size before allocating any trajectory. */
 if(nrow<=0 || (size_t)nrow>SIZE_MAX/sizeof(float)){
   err_msg("MAXSTOR must be a positive number of rows");
   exit(-1);
 }
 storage=(float **)malloc((MAXODE+1)*sizeof(float *));
 MAXSTOR=nrow;
 storind=0;
 if(storage!=NULL){
   i=0;
   while((storage[i]=(float *)malloc(nrow*sizeof(float)))!=NULL){
   i++;
   if(i==ncol){
     allocated_rows=nrow; /* XPP Lab fix: record physical capacity. */
     return;
   }
   }
 
 }
 /*  } */
 /*  plintf("col=%d\n",i); */
err_msg("Cannot allocate sufficient storage");
   exit(0);
}


void free_storage(ncol)
int ncol;
{
  int i;
  for(i=0;i<ncol;i++)free(storage[i]);
  free(storage);
  storage=NULL; /* XPP Lab fix: clear capacity when the model closes. */
  allocated_rows=0;
  if(WORK)free(WORK);
  
}

 





















