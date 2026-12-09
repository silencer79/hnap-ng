#include <stdlib.h>
#include "libconfig.h"
void config_init(config_t*c){(void)c;abort();}
void config_destroy(config_t*c){(void)c;abort();}
int config_read_file(config_t*c, const char*f){(void)c;(void)f;abort();}
const char* config_error_file(const config_t*c){(void)c;abort();}
int config_error_line(const config_t*c){(void)c;abort();}
const char* config_error_text(const config_t*c){(void)c;abort();}
config_setting_t* config_lookup(const config_t*c, const char*n){(void)c;(void)n;abort();}
int config_setting_lookup_int64(const config_setting_t*s, const char*n, long long*v){(void)s;(void)n;(void)v;abort();}
int config_setting_lookup_int(const config_setting_t*s, const char*n, int*v){(void)s;(void)n;(void)v;abort();}
int config_setting_lookup_float(const config_setting_t*s, const char*n, double*v){(void)s;(void)n;(void)v;abort();}
config_setting_t* config_setting_get_member(const config_setting_t*s, const char*n){(void)s;(void)n;abort();}
int config_setting_length(const config_setting_t*s){(void)s;abort();}
int config_setting_get_int_elem(const config_setting_t*s, int i){(void)s;(void)i;abort();}
