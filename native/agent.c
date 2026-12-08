/* QuietInference: small AGX-only privileged session helper. No fan writes.
 * Private interface documented at github.com/maderix/apple-gpu-dvfs.
 * Build on macOS: xcrun clang -O2 -Wall -Wextra -framework IOKit -framework CoreFoundation agent.c -o agent
 */
#include <CoreFoundation/CoreFoundation.h>
#include <IOKit/IOKitLib.h>
#include <sys/file.h>
#include <sys/stat.h>
#include <sys/sysctl.h>
#include <fcntl.h>
#include <poll.h>
#include <signal.h>
#include <unistd.h>
#include <stdio.h>
#include <stdlib.h>
#include <stdint.h>
#include <string.h>
#include <errno.h>
#include <time.h>
#include <inttypes.h>
#define LOCK "/var/run/quietinference.lock"
#define STATE "/var/run/quietinference.state"
static volatile sig_atomic_t stopped=0;
static void stop(int s){(void)s;stopped=1;}
static io_service_t gpu=0;
static int64_t getcap(void){
 CFTypeRef v=IORegistryEntryCreateCFProperty(gpu,CFSTR("MaxGPUAbsolutePower"),NULL,0);
 int64_t n=-1;
 if(v){if(CFGetTypeID(v)==CFNumberGetTypeID() && !CFNumberGetValue((CFNumberRef)v,kCFNumberSInt64Type,&n)) n=-1; CFRelease(v);}
 return n;
}
static int valid(int64_t n){return n>=1000 && n<=300000;}
static int findgpu(void){
 io_iterator_t iter=0; io_service_t s;
 if(IOServiceGetMatchingServices(kIOMainPortDefault,IOServiceMatching("AGXAccelerator"),&iter)!=KERN_SUCCESS)return 0;
 while((s=IOIteratorNext(iter))){
   if(gpu){IOObjectRelease(s);IOObjectRelease(gpu);gpu=0;IOObjectRelease(iter);return 0;}
   gpu=s;
 }
 IOObjectRelease(iter);return gpu!=0;
}
static int setcap(int64_t n){
 CFNumberRef num=CFNumberCreate(NULL,kCFNumberSInt64Type,&n);
 if(!num)return 0;
 const void *keys[]={CFSTR("SetMaxGPUAbsolutePower"),CFSTR("AbsoluteTarget")};
 const void *vals[]={kCFBooleanTrue,num};
 CFDictionaryRef d=CFDictionaryCreate(NULL,keys,vals,2,&kCFTypeDictionaryKeyCallBacks,&kCFTypeDictionaryValueCallBacks);
 if(!d){CFRelease(num);return 0;}
 kern_return_t rc=IORegistryEntrySetCFProperties(gpu,d);CFRelease(d);CFRelease(num);
 if(rc!=KERN_SUCCESS)return 0;
 for(int i=0;i<20;i++){if(getcap()==n)return 1;usleep(100000);}
 return 0;
}
static int write_state(const char *boot,int64_t n){
 int fd=open(STATE,O_WRONLY|O_CREAT|O_EXCL|O_NOFOLLOW,0600);
 if(fd<0)return 0;
 char b[256];int len=snprintf(b,sizeof b,"%s %" PRId64 "\n",boot,n);
 int ok=len>0 && len<(int)sizeof b && write(fd,b,(size_t)len)==len && fsync(fd)==0;
 close(fd);if(!ok)unlink(STATE);return ok;
}
static int read_state(char *boot,int64_t *n){
 int fd=open(STATE,O_RDONLY|O_NOFOLLOW);if(fd<0)return errno==ENOENT?0:-1;
 struct stat st;char b[256];
 if(fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077)){close(fd);return -1;}
 ssize_t len=read(fd,b,sizeof b-1);close(fd);if(len<=0)return -1;b[len]=0;
 return sscanf(b,"%127s %" SCNd64,boot,n)==2 && valid(*n)?1:-1;
}
static int restore(int64_t original){
 if(getcap()==original || setcap(original)){if(unlink(STATE)&&errno!=ENOENT)return 0;return 1;}return 0;
}
static void out(const char *s){puts(s);fflush(stdout);}
static void ok(int64_t n){printf("OK %" PRId64 "\n",n);fflush(stdout);}
int main(int argc,char **argv){
 int recover=argc==2&&!strcmp(argv[1],"--recover");
 if((argc!=1&&!recover)||geteuid()!=0){out("ERR root session required");return 1;}
 int fd=open(LOCK,O_CREAT|O_RDWR|O_NOFOLLOW,0600);struct stat st;
 if(fd<0||fstat(fd,&st)||!S_ISREG(st.st_mode)||st.st_uid!=0||(st.st_mode&077)||flock(fd,LOCK_EX|LOCK_NB)){out("ERR another session or unsafe lock");return 1;}
 char boot[128]={0},savedboot[128]={0};size_t len=sizeof boot;int64_t saved=0;
 if(sysctlbyname("kern.bootsessionuuid",boot,&len,NULL,0)||!boot[0]||!memchr(boot,0,sizeof boot)){out("ERR cannot identify boot session");return 1;}
 int state=read_state(savedboot,&saved);
 if(state<0){out("ERR invalid recovery file; inspect /var/run/quietinference.state");return 1;}
 if(state==1 && strcmp(boot,savedboot)){if(unlink(STATE)){out("ERR cannot clear old boot record");return 1;}state=0;}
 if(state==1&&!recover){out("ERR unfinished session; run Recover.command");return 1;}
 if(recover&&!state){out("OK no same-boot recovery pending");return 0;}
 if(!findgpu()||!valid(getcap())){out("ERR AGX GPU or numeric power cap unavailable; no writes performed");return 1;}
 signal(SIGPIPE,SIG_IGN);signal(SIGTERM,stop);signal(SIGINT,stop);signal(SIGHUP,stop);
 if(recover){if(restore(saved)){ok(saved);return 0;}out("ERR recovery failed; record retained");return 1;}
 int64_t original=getcap();if(!valid(original)){out("ERR invalid original cap");return 1;}
 printf("READY %" PRId64 "\n",original);fflush(stdout);
 int dirty=0,rc=0;char line[128];size_t pos=0;
 while(!stopped){
   struct pollfd p={STDIN_FILENO,POLLIN,0};int r=poll(&p,1,20000);
   if(r<0&&errno==EINTR)continue;if(r<=0)break;
   char ch;ssize_t k=read(STDIN_FILENO,&ch,1);if(k!=1)break;
   if(ch!='\n'){if(pos>=sizeof line-1)break;line[pos++]=ch;continue;}
   line[pos]=0;pos=0;
   if(!strcmp(line,"GET")){int64_t n=getcap();if(!valid(n)){out("ERR readback unavailable");rc=1;break;}ok(n);}
   else if(!strcmp(line,"RESTORE")||!strcmp(line,"QUIT")){
     int quit=!strcmp(line,"QUIT");
     if(dirty&&!restore(original)){out("ERR restore failed; recovery record retained");rc=1;break;}
     dirty=0;ok(getcap());if(quit)break;
   }else if(!strncmp(line,"SET ",4)){
     char *end=NULL;errno=0;int64_t n=strtoll(line+4,&end,10);
     if(errno||end==line+4||*end||n<1000||n>original){out("ERR cap outside permitted range");continue;}
     if(!dirty){if(getcap()!=original){out("ERR original cap changed externally; restart session");rc=1;break;}if(!write_state(boot,original)){out("ERR cannot save recovery record");rc=1;break;}dirty=1;}
     if(!setcap(n)){out("ERR GPU cap write or exact readback failed; restoring");rc=1;break;}
     ok(n);
   }else{out("ERR unknown command");rc=1;break;}
 }
 if(dirty&&!restore(original)){fprintf(stderr,"QuietInference: restore failed. Run Recover.command.\n");rc=1;}
 IOObjectRelease(gpu);close(fd);return rc;
}
