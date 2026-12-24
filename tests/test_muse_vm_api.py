"""Run the production token refresh against scripted HTTP answers: only a 401 revokes."""
import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
SDK = ROOT / 'components/passport_muse/sdk'
source = (SDK / 'vm_api.c').read_text()
code = source[source.index('static char *make_device_body('):source.index('int vm_api_fetch_vms(')]
code += source[source.index('static int parse_token_pair('):source.index('void vm_list_free(')]
prelude = r'''
#include <assert.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"
#include "vm_api.h"
#define ESP_LOGI(...) ((void)0)
#define ESP_LOGE(...) ((void)0)
#define HTTP_METHOD_POST 1
#define MINT_TOKEN_PATH "/mint"
#define REFRESH_TOKEN_PATH "/refresh"
typedef struct { char *buf; int len, cap; int64_t date_s; } resp_buf_t;
static char s_sdk_token[64] = "mgst_fixture";
static int answer, requests;
static void make_api_url(char *out, size_t cap, const char *path) { snprintf(out, cap, "https://api.muse.ai%s", path); }
static int http_json_with_retries(const char *url, int method, const char *auth, const char *body,
                                  resp_buf_t *resp, int *status) {
    (void)url; (void)method; requests++;
    assert(!strcmp(auth, "Bearer hatch_refresh:secret"));
    assert(strstr(body, "\"device_id\":\"gadget-000000\"") && strstr(body, "mgst_fixture"));
    *status = answer;
    if (answer == 401 || answer == 403) return VM_API_ERR_AUTH;
    if (answer != 200) return VM_API_ERR_FAILED;
    resp->buf = strdup("{\"access_token\":\"a\",\"refresh_token\":\"r\",\"expires_in\":3600}");
    resp->len = (int)strlen(resp->buf);
    return 0;
}
'''
checks = r'''
static int refresh(int status, vm_device_tokens_t *t) {
    answer = status;
    return vm_api_refresh_device_token(NULL, "hatch_refresh:secret", "gadget-000000", t, NULL);
}
int main(void) {
    vm_device_tokens_t t;
    assert(refresh(401, &t) == VM_API_ERR_REVOKED);   /* pair again */
    assert(refresh(403, &t) == VM_API_ERR_AUTH);      /* refused for now: keep the pairing */
    assert(refresh(500, &t) == VM_API_ERR_FAILED);
    assert(refresh(200, &t) == 0 && !strcmp(t.access_token, "a") && t.expires_in_s == 3600);
    assert(requests == 4);
    vm_device_tokens_free(&t);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    path = Path(tmp) / 'vm_api_test.c'
    path.write_text(prelude + code + checks)
    cjson = Path(os.environ.get('IDF_PATH') or '/opt/esp-idf') / 'components/json/cJSON'
    if not (cjson / 'cJSON.c').is_file():
        cjson = ROOT / 'tests/vendor/cjson'
    subprocess.run([os.environ.get('CC', 'cc'), '-std=gnu11', '-Wall', '-Wextra', '-Werror', '-Wno-unused-parameter', '-fsanitize=address,undefined',
                    '-I', str(cjson), '-I', str(SDK), str(path), str(cjson / 'cJSON.c'), '-o', str(path.with_suffix(''))], check=True)
    subprocess.run([str(path.with_suffix(''))], check=True)
print('Muse token refresh: 401 revokes, 403 and 5xx keep the pairing: PASS')
