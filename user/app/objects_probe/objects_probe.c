#include "objects_probe.h"

#include "app.h"

#include <stdint.h>
#include <stdio.h>

static void probe_click_cb(lv_event_t * event)
{
    (void)event;
    printf("[probe] clicked\n");
    fflush(stdout);
}

static void probe_value_cb(lv_event_t * event)
{
#if LVGL_VERSION_MAJOR >= 9
    int32_t value = lv_slider_get_value(lv_event_get_target_obj(event));
#else
    int32_t value = lv_slider_get_value(lv_event_get_target(event));
#endif
    (void)value;
    printf("[probe] value=%ld\n", (long)value);
    fflush(stdout);
}

static void probe_report(const char * name, const void * address)
{
    printf("[probe] cb %s %p\n", name, address);
    fflush(stdout);
}

void objects_probe_create(void)
{
    lv_obj_t * screen = app_screen_active();
    app_set_name("probe_screen");
    lv_obj_set_style_bg_color(screen, lv_color_hex(0x141821), 0);
    lv_obj_set_style_bg_opa(screen, LV_OPA_COVER, 0);

    lv_obj_t * panel = lv_obj_create(screen);
    app_obj_set_name(panel, "probe_panel");
    lv_obj_set_pos(panel, 24, 24);
    lv_obj_set_size(panel, 400, 260);
    lv_obj_set_style_bg_color(panel, lv_color_hex(0x1E293B), 0);
    lv_obj_set_style_bg_opa(panel, LV_OPA_COVER, 0);
    lv_obj_set_style_radius(panel, 12, 0);

    lv_obj_t * title = lv_label_create(panel);
    app_obj_set_name(title, "probe_title");
    lv_label_set_text(title, "object snapshot probe");
    lv_obj_set_pos(title, 16, 16);

    lv_obj_t * button = app_button_create(panel);
    app_obj_set_name(button, "probe_button");
    lv_obj_set_pos(button, 16, 64);
    lv_obj_set_size(button, 160, 48);
    lv_obj_add_event_cb(button, probe_click_cb, LV_EVENT_CLICKED, NULL);

    lv_obj_t * button_label = lv_label_create(button);
    app_obj_set_name(button_label, "probe_button_label");
    lv_label_set_text(button_label, "Click");
    lv_obj_center(button_label);

    lv_obj_t * slider = lv_slider_create(panel);
    app_obj_set_name(slider, "probe_slider");
    lv_obj_set_pos(slider, 16, 140);
    lv_obj_set_size(slider, 240, 16);
    lv_slider_set_range(slider, 0, 100);
    lv_slider_set_value(slider, 40, LV_ANIM_OFF);
    lv_obj_add_event_cb(slider, probe_value_cb, LV_EVENT_VALUE_CHANGED, NULL);

    lv_obj_t * twin_a = lv_obj_create(screen);
    lv_obj_set_pos(twin_a, 24, 320);
    lv_obj_set_size(twin_a, 200, 120);
    lv_obj_set_style_bg_color(twin_a, lv_color_hex(0x334155), 0);
    lv_obj_set_style_bg_opa(twin_a, LV_OPA_COVER, 0);

    lv_obj_t * twin_b = lv_obj_create(twin_a);
    lv_obj_set_pos(twin_b, 16, 16);
    lv_obj_set_size(twin_b, 120, 60);
    lv_obj_set_style_bg_color(twin_b, lv_color_hex(0x475569), 0);
    lv_obj_set_style_bg_opa(twin_b, LV_OPA_COVER, 0);

    lv_obj_t * hidden = lv_obj_create(screen);
    app_obj_set_name(hidden, "probe_hidden");
    lv_obj_set_pos(hidden, 500, 24);
    lv_obj_set_size(hidden, 120, 80);
    app_obj_set_hidden(hidden, true);

    lv_obj_t * unbound = lv_obj_create(screen);
    app_obj_set_name(unbound, "probe_unbound");
    lv_obj_set_pos(unbound, 500, 140);
    lv_obj_set_size(unbound, 120, 80);

    probe_report("probe_click_cb", (const void *)(uintptr_t)probe_click_cb);
    probe_report("probe_value_cb", (const void *)(uintptr_t)probe_value_cb);
    printf("[probe] created\n");
    fflush(stdout);
}
