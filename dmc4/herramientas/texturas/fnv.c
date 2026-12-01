#include <stdint.h>
#include <stddef.h>
uint64_t fnv(const uint8_t* b, size_t n){uint64_t h=1469598103934665603ull;for(size_t i=0;i<n;i++){h^=b[i];h*=1099511628211ull;}return h;}
