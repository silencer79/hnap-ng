/* Minimal-Stub fuer libconfig, nur damit phy_config.c (unveraendert) uebersetzt.
 * phy_config_load_file() wird vom Dump-Programm NICHT aufgerufen. */
#ifndef STUB_LIBCONFIG_H
#define STUB_LIBCONFIG_H
typedef struct { int dummy; } config_t;
typedef struct { int dummy; } config_setting_t;
void config_init(config_t*);
void config_destroy(config_t*);
int config_read_file(config_t*, const char*);
const char* config_error_file(const config_t*);
int config_error_line(const config_t*);
const char* config_error_text(const config_t*);
config_setting_t* config_lookup(const config_t*, const char*);
int config_setting_lookup_int64(const config_setting_t*, const char*, long long*);
int config_setting_lookup_int(const config_setting_t*, const char*, int*);
int config_setting_lookup_float(const config_setting_t*, const char*, double*);
config_setting_t* config_setting_get_member(const config_setting_t*, const char*);
int config_setting_length(const config_setting_t*);
int config_setting_get_int_elem(const config_setting_t*, int);
#endif
