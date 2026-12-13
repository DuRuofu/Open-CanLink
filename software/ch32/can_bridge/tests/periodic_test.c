#include "command_handler.h"
#include "can_driver.h"
#include <assert.h>
#include <stdio.h>
#include <string.h>

volatile uint32_t g_sys_tick_ms;
uint32_t led_grb;
const char *bridge_clock = "HSE";
static unsigned sent[2];
static can_status_t state;
static bool invalid, inject;
bool session_invalid(void) { return invalid; }

int32_t ws2812_readback(void) { return 0; }
bool can_driver_start(bool listen) { state.state = listen ? CAN_STATE_LISTEN : CAN_STATE_RUNNING; return true; }
void can_driver_stop(void) { state.state = CAN_STATE_STOPPED; }
bool can_driver_set_bitrate(uint32_t bitrate) { return true; }
const char *can_driver_tx_error(void) { return "listen_only"; }
void can_driver_set_filter(const can_filter_entry_t *filters, uint8_t count) {}
void can_driver_get_status(can_status_t *out) { *out = state; if (inject) periodic_revoke(); }
bool can_driver_send(uint32_t id, bool ext, uint8_t dlc, const uint8_t *data, bool periodic)
{
    if (state.state != CAN_STATE_RUNNING) return false;
    ++sent[ext];
    return true;
}

static void expect(const char *line, const char *part)
{
    parsed_cmd_t c;
    char out[256];
    assert(protocol_parse(line, &c));
    int n = command_handler_process(&c, out, sizeof out);
    assert(n > 0 && n == (int)strlen(out) && strstr(out, part));
}

static void tick(unsigned ms)
{
    while (ms--) {
        ++g_sys_tick_ms;
        periodic_watchdog();
        command_handler_periodic_tick();
    }
}

#define START(id, ext) "{\"cmd\":\"periodic_start\",\"id\":" #id ",\"ext\":" #ext ",\"rid\":5,\"period_ms\":10,\"data\":[]}"
#define EMPTY "\"tasks\":[]"
#define OK "\"status\":\"ok\""

int main(void)
{
    parsed_cmd_t c;
    command_handler_init();
    assert(!protocol_parse("{\"cmd\":\"periodic_stop\",\"id\":2048,\"ext\":false}", &c));
    assert(!protocol_parse("{\"cmd\":\"heartbeat\",\"rid\":3,\"rid\":5}", &c));
    expect(START(2048,true), "CAN not running");
    expect("{\"cmd\":\"can_listen\"}", OK);
    expect("{\"cmd\":\"get_status\"}", "listen_only");
    expect("{\"cmd\":\"send\",\"id\":1,\"data\":[]}", "listen_only");
    expect(START(1,false), "listen_only");
    expect("{\"cmd\":\"can_stop\"}", OK);
    expect("{\"cmd\":\"can_start\"}", OK);
    expect("{\"cmd\":\"periodic_start\",\"id\":1,\"period_ms\":1,\"data\":[]}", "Requires rid");
    expect(START(2048,true), "[2048,1]");
    expect("{\"cmd\":\"periodic_stop\",\"id\":2048}", EMPTY);
    expect(START(291,true), OK);
    expect(START(291,false), OK);
    expect("{\"cmd\":\"periodic_stop\",\"id\":291}", "Ambiguous");
    tick(10);
    assert(sent[0] == 1 && sent[1] == 1);
    expect("{\"cmd\":\"periodic_stop\",\"id\":291,\"ext\":true}", "\"tasks\":[[291,0]]");
    expect(START(0,false), OK);
    expect(START(2047,false), OK);
    expect(START(536870911,true), OK);
    expect(START(536870911,true), OK);
    expect(START(2048,true), "No free");
    expect("{\"cmd\":\"periodic_stop_all\",\"rid\":4294967295}", EMPTY);
    tick(60000);
    assert(sent[0] == 1 && sent[1] == 1);
    g_sys_tick_ms = UINT32_MAX - 90;
    expect(START(2048,true), OK);
    tick(150);
    expect("{\"cmd\":\"heartbeat\",\"rid\":5}", OK);
    tick(150);
    expect("{\"cmd\":\"heartbeat\",\"rid\":4}", "inactive");
    tick(50);
    assert(sent[1] == 35);
    expect("{\"cmd\":\"heartbeat\",\"rid\":5}", EMPTY);
    expect(START(2048,true), OK);
    periodic_revoke();
    expect("{\"cmd\":\"get_periodic\"}", EMPTY);
    expect(START(2048,true), OK);
    state.state = CAN_STATE_BUS_OFF;
    tick(1);
    expect("{\"cmd\":\"get_periodic\"}", EMPTY);
    state.state = CAN_STATE_RUNNING;
    inject = true;
    expect(START(1,false), "revoked");
    inject = false;
    expect("{\"cmd\":\"get_periodic\"}", EMPTY);
    expect("{\"cmd\":\"set_filter\",\"filter\":[],\"rid\":72}", "\"rid\":72");
    expect(START(1,false), OK);
    g_sys_tick_ms += 200;
    expect("{\"cmd\":\"heartbeat\",\"rid\":5}", "inactive");
    invalid = true;
    char out[320];
    assert(protocol_parse(START(1,false), &c));
    assert(!command_handler_process(&c, out, sizeof out));
    puts("PASS: periodic identity, capacity, stop, heartbeat, wrap, revoke, bus-off");
}
