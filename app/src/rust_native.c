/* SDL keeps the stable desktop independent of an optional Rust installation.
   One versioned ABI handles compiled model ownership, cancellation and arrays. */
#include "rust_native.h"
#include <SDL3/SDL.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

static struct {
  SDL_SharedObject *library;
  uint32_t (*version)(void);
  uint64_t (*model)(const void *,size_t), (*prepare)(uint64_t);
  uint64_t (*model_resources)(const void *,size_t,uint32_t,const void *,size_t);
  int32_t (*call)(uint64_t,uint32_t,const void *,size_t);
  int32_t (*cancel)(uint64_t), (*status)(uint64_t), (*release)(uint64_t);
  ptrdiff_t (*copy)(uint64_t,uint32_t,void *,size_t);
  uint64_t (*document)(const void *, size_t), (*edit)(uint64_t, uint64_t, const void *, size_t);
  uint64_t compiled, request, document_id, revision;
  char editor_path[1024], *editor_source;
  char hash[65], resource_dir[1024], options[32768];
  size_t used;
  bool registers;
  unsigned operation;
  SDL_Thread *thread;
} abi;

static bool load_api(char *message, size_t cap) {
  if (abi.library) return true;
#ifdef _WIN32
  const char *name = "xpplab_native.dll";
#elif defined(__APPLE__)
  const char *name = "libxpplab_native.dylib";
#else
  const char *name = "libxpplab_native.so";
#endif
  char adjacent[2048];
  snprintf(adjacent, sizeof adjacent, "%s%s", SDL_GetBasePath(), name);
  const char *path = SDL_getenv("XPPLAB_RUST_LIBRARY");
  abi.library = SDL_LoadObject(path && *path ? path : adjacent);
  if (!abi.library) {
    snprintf(message, cap, "Could not load %s. Put it beside XPP Lab or set XPPLAB_RUST_LIBRARY.", name);
    return false;
  }
#define LOAD(member) do { \
  SDL_FunctionPointer symbol = SDL_LoadFunction(abi.library, "xpr_" #member); \
  if (!symbol || sizeof symbol != sizeof abi.member) goto incompatible; \
  memcpy(&abi.member,&symbol,sizeof symbol); \
} while (0)
  LOAD(version); LOAD(model); LOAD(model_resources); LOAD(prepare); LOAD(call); LOAD(cancel); LOAD(status); LOAD(release); LOAD(copy);
#undef LOAD
  if (abi.version() == 1) return true;
incompatible:
  SDL_UnloadObject(abi.library);
  memset(&abi, 0, sizeof abi);
  snprintf(message, cap, "The native Rust library must implement ABI version 1.");
  return false;
}

static bool metadata(uint64_t h, char *out, size_t cap) {
  ptrdiff_t n = abi.copy(h,0,NULL,0);
  if (n <= 0 || (size_t)n >= cap || abi.copy(h,0,out,(size_t)n) != n) return false;
  out[n]=0;
  return true;
}

static int SDLCALL calculate(void *unused) {
  (void)unused;
  return abi.call(abi.request, abi.operation, abi.options, abi.used);
}

bool rust_native_busy(void) { return abi.thread != NULL; }

bool rust_native_start(const char *path, const char *hash, const char *root, bool registers, unsigned operation, const char **args, char *message, size_t cap) {
  if (abi.thread || !load_api(message,cap)) return false;
  if (!abi.compiled || strcmp(abi.hash,hash) || strcmp(abi.resource_dir,root) || abi.registers!=registers) {
    size_t size=0;
    SDL_PathInfo file;
    void *bytes=NULL;
    if (SDL_GetPathInfo(path,&file) && file.size<=65536) bytes=SDL_LoadFile(path,&size);
    if (!bytes) { snprintf(message,cap,"Could not read the bounded Rust model."); return false; }
    uint32_t mode=(*root?2u:0u)|(registers?256u:0u);
    uint64_t h=mode ? abi.model_resources(bytes,size,mode,root,strlen(root)) : abi.model(bytes,size);
    SDL_free(bytes);
    if (!h || abi.status(h)!=0) {
      if (!metadata(h,message,cap)) snprintf(message,cap,"Native model load failed.");
      abi.release(h); return false;
    }
    /* A file change between UI fingerprinting and parsing cannot publish a mismatched model. */
    char inspect[32768];
    if (!metadata(h,inspect,sizeof inspect) || !strstr(inspect,hash)) {
      snprintf(message,cap,"Source changed while opening the Rust model."); abi.release(h); return false;
    }
    abi.release(abi.compiled); abi.compiled=h; abi.registers=registers;
    snprintf(abi.hash,sizeof abi.hash,"%s",hash);
    snprintf(abi.resource_dir,sizeof abi.resource_dir,"%s",root);
  }
  abi.operation=operation;
  abi.used=0;
  for (; *args; ++args) {
    size_t len=strlen(*args)+1;
    if (len>sizeof abi.options-abi.used) { snprintf(message,cap,"Rust options exceed 32 KiB."); return false; }
    memcpy(abi.options+abi.used,*args,len); abi.used+=len;
  }
  abi.request=abi.prepare(abi.compiled);
  if (abi.request) abi.thread=SDL_CreateThread(calculate,"Rust numerical integration",NULL);
  if (!abi.thread) {
    abi.release(abi.request); abi.request=0;
    snprintf(message,cap,"Could not start the Rust integration thread."); return false;
  }
  snprintf(message,cap,"Running on the persistent Rust native ABI."); return true;
}

static bool trajectory(Trajectory *t) {
  char header[16384];
  ptrdiff_t length=abi.copy(abi.operation == 2 ? abi.compiled : abi.request,4,header,sizeof header);
  if (length<3 || (size_t)length>sizeof header || header[length-1]) return false;
  int cols=0;
  for (ptrdiff_t i=0;i<length;i++) if (!header[i]) cols++;
  ptrdiff_t bytes=abi.copy(abi.request,1,NULL,0);
  if (cols<2 || cols>193 || bytes<0 || bytes % sizeof(double)) return false;
  size_t rows=(size_t)bytes/sizeof(double);
  if (rows>100001 || rows>1000000/(size_t)cols) return false;
  t->nrows=(int)rows; t->ncols=cols;
  t->names=calloc((size_t)cols,sizeof *t->names);
  t->cols=calloc((size_t)cols,sizeof *t->cols);
  if (!t->names || !t->cols) goto failure;
  const char *p=header;
  for(int j=0;j<cols;j++){
    size_t len=strlen(p);
    if(!len || len>=APP_NAME_LEN) goto failure;
    memcpy(t->names[j],p,len+1); p+=len+1;
    t->cols[j]=calloc(rows ? rows : 1,sizeof(double));
    if(!t->cols[j]) goto failure;
  }
  if(!rows) return true;
  if (abi.copy(abi.request,1,t->cols[0],(size_t)bytes)!=bytes) goto failure;
  int col=1;
  for (int block=2;block<=3;block++) {
    ptrdiff_t len=abi.copy(abi.request,(uint32_t)block,NULL,0);
    if (len<0 || len%bytes || len/bytes>cols-col) goto failure;
    int count=(int)(len/bytes);
    if (!count) continue;
    double *buf=malloc((size_t)len);
    if (!buf) goto failure;
    if (abi.copy(abi.request,(uint32_t)block,buf,(size_t)len)!=len) { free(buf); goto failure; }
    for (size_t i=0;i<rows;i++) for (int j=0;j<count;j++) t->cols[col+j][i]=buf[i*count+j];
    free(buf); col+=count;
  }
  if(col==cols) return true;
failure:
  app_free_trajectory(t); return false;
}

bool rust_native_poll(bool wait, Trajectory *out, char *message, size_t cap, int *code, char **analysis_json) {
  if (!abi.thread || (!wait && SDL_GetThreadState(abi.thread)!=SDL_THREAD_COMPLETE)) return false;
  SDL_WaitThread(abi.thread,code); abi.thread=NULL;
  if (abi.operation != 2 && *code >= 0) {
    ptrdiff_t n=abi.copy(abi.request,0,NULL,0);
    char *data=n>0 && n<=8*1024*1024 ? SDL_malloc((size_t)n+1) : NULL;
    if (!data || abi.copy(abi.request,0,data,(size_t)n)!=n || !trajectory(out)) {
      SDL_free(data); *code=-1; snprintf(message,cap,"Scientific result exceeds desktop limits or has inconsistent dimensions.");
    } else {
      data[n]=0; *analysis_json=data;
      ptrdiff_t length=abi.copy(abi.request,5,message,cap-1);
      if(length>0 && (size_t)length<cap) message[length]=0;
      else snprintf(message,cap,"Periodic result: %d rows.",out->nrows);
    }
  } else if (!metadata(abi.request,message,cap)) {
    snprintf(message,cap,"Native Rust result has no readable diagnostic."); *code=-1;
  } else if (*code>=0 && !trajectory(out)) {
    snprintf(message,cap,"Rust output exceeded the desktop limits or had inconsistent dimensions."); *code=-1;
  }
  abi.release(abi.request); abi.request=0; return true;
}

void rust_native_close_editor(void) {
  if (abi.document_id)
    abi.release(abi.document_id);
  abi.document_id = 0;
  abi.revision = 0;
  SDL_free(abi.editor_source);
  abi.editor_source = NULL;
}

bool rust_native_compile_text(const char *source, char *message, size_t cap) {
  if (!load_api(message, cap))
    return false;
  uint64_t h = abi.model(source, strlen(source));
  bool ok = h && abi.status(h) == 0;
  if (ok)
    snprintf(message, cap, "Rust compiled the current editor text.");
  else if (!metadata(h, message, cap))
    snprintf(message, cap, "Rust could not compile the editor text.");
  abi.release(h);
  return ok;
}

bool rust_native_edit(const char *path, const char *source, const char **args, char **updated, char *message,
                      size_t cap) {
  *updated = NULL;
  if (!load_api(message, cap))
    return false;
  if (!abi.document || !abi.edit) {
    SDL_FunctionPointer open_editor = SDL_LoadFunction(abi.library, "xpr_document");
    SDL_FunctionPointer apply = SDL_LoadFunction(abi.library, "xpr_edit");
    if (!open_editor || !apply || sizeof open_editor != sizeof abi.document ||
        sizeof apply != sizeof abi.edit) {
      snprintf(message, cap, "This Rust library lacks the source editor interface.");
      return false;
    }
    memcpy(&abi.document, &open_editor, sizeof open_editor);
    memcpy(&abi.edit, &apply, sizeof apply);
  }
  if (!abi.document_id || strcmp(path, abi.editor_path) || !abi.editor_source ||
      strcmp(source, abi.editor_source)) {
    rust_native_close_editor();
    abi.document_id = abi.document(source, strlen(source));
    if (!abi.document_id || abi.status(abi.document_id) != 0) {
      if (!metadata(abi.document_id, message, cap))
        snprintf(message, cap, "Could not open Rust document.");
      rust_native_close_editor();
      return false;
    }
    snprintf(abi.editor_path, sizeof abi.editor_path, "%s", path);
  }
  char tokens[4096];
  size_t used = 0;
  for (; *args; args++) {
    size_t n = strlen(*args);
    if (n >= sizeof tokens - used) {
      snprintf(message, cap, "Source edit exceeds 4096 bytes.");
      return false;
    }
    memcpy(tokens + used, *args, n + 1);
    used += n + 1;
  }
  uint64_t h = abi.edit(abi.document_id, abi.revision, tokens, used ? used - 1 : 0);
  bool ok = false;
  if (!h || abi.status(h) != 0) {
    if (!metadata(h, message, cap))
      snprintf(message, cap, "Rust rejected this source edit.");
  } else {
    char info[256];
    unsigned long long rev;
    ptrdiff_t n = abi.copy(h, 4, NULL, 0);
    if (n >= 0 && n <= 2 * 1024 * 1024 && metadata(h, info, sizeof info) &&
        sscanf(info, "{\"backend\":\"rust\",\"revision\":%llu", &rev) == 1) {
      char *text = malloc((size_t)n + 1);
      if (text && abi.copy(h, 4, text, (size_t)n) == n) {
        text[n] = 0;
        SDL_free(abi.editor_source);
        abi.editor_source = SDL_strdup(text);
        if (abi.editor_source) {
          *updated = text;
          abi.revision = (uint64_t)rev;
          ok = true;
        } else
          free(text);
      } else
        free(text);
    }
    if (!ok) {
      snprintf(message, cap, "Could not copy the edited source.");
      rust_native_close_editor();
    }
  }
  abi.release(h);
  return ok;
}

void rust_native_cancel(void) { if (abi.request) abi.cancel(abi.request); }
void rust_native_stop(void) {
  if (abi.thread) {
    rust_native_cancel(); SDL_WaitThread(abi.thread,NULL); abi.release(abi.request);
  }
  if (abi.library) {
    rust_native_close_editor();
    abi.release(abi.compiled); SDL_UnloadObject(abi.library);
  }
  memset(&abi,0,sizeof abi);
}
