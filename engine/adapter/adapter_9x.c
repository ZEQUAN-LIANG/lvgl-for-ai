#include "adapter.h"
#include "adapter_internal.h"

#include "lvgl.h"
#include "lodepng.h"
#if LVGL_VERSION_MAJOR == 9 && LVGL_VERSION_MINOR >= 4
#include "src/core/lv_obj_class_private.h"
#include "src/misc/lv_event_private.h"
#endif

#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifndef LVGL_SRC_PATH
#define LVGL_SRC_PATH ""
#endif

#define STRINGIFY_INNER(value) #value
#define STRINGIFY(value)       STRINGIFY_INNER(value)
#define LVGL_VERSION_STRING                                                    \
    STRINGIFY(LVGL_VERSION_MAJOR)                                              \
    "." STRINGIFY(LVGL_VERSION_MINOR) "." STRINGIFY(LVGL_VERSION_PATCH)

struct adapter {
    adapter_common_t common;
    bool lvgl_initialized;
    lv_display_t * display;
    lv_indev_t * pointer;
    lv_indev_t * keypad;
    lv_indev_t * encoder;
    lv_indev_t * real_pointer;
    lv_indev_t * real_keypad;
};

_Static_assert(offsetof(struct adapter, common) == 0,
               "adapter_common_t must be the first member of struct adapter");

static void pointer_read_cb(lv_indev_t * indev, lv_indev_data_t * data)
{
    adapter_t * adapter = (adapter_t *)lv_indev_get_user_data(indev);
    if(adapter == NULL) return;
    data->point.x = adapter->common.pointer_x;
    data->point.y = adapter->common.pointer_y;
    data->state = adapter->common.pointer_pressed ? LV_INDEV_STATE_PRESSED
                                                  : LV_INDEV_STATE_RELEASED;
    data->continue_reading = false;
}

static void keypad_read_cb(lv_indev_t * indev, lv_indev_data_t * data)
{
    adapter_t * adapter = (adapter_t *)lv_indev_get_user_data(indev);
    if(adapter == NULL) return;
    data->key = adapter->common.keypad_key;
    data->state = adapter->common.keypad_pressed ? LV_INDEV_STATE_PRESSED
                                                 : LV_INDEV_STATE_RELEASED;
    adapter->common.keypad_reads++;
    data->continue_reading = false;
}

static void encoder_read_cb(lv_indev_t * indev, lv_indev_data_t * data)
{
    adapter_t * adapter = (adapter_t *)lv_indev_get_user_data(indev);
    if(adapter == NULL) return;
    data->enc_diff = (int16_t)adapter->common.encoder_diff;
    data->state = LV_INDEV_STATE_RELEASED;
    adapter->common.encoder_diff = 0;
    adapter->common.encoder_reads++;
    data->continue_reading = false;
}

static void real_pointer_read_cb(lv_indev_t * indev, lv_indev_data_t * data)
{
    adapter_t * adapter = (adapter_t *)lv_indev_get_user_data(indev);
    if(adapter == NULL) return;
    data->point.x = adapter->common.real_pointer_x;
    data->point.y = adapter->common.real_pointer_y;
    data->state = adapter->common.real_pointer_pressed
                      ? LV_INDEV_STATE_PRESSED
                      : LV_INDEV_STATE_RELEASED;
    data->continue_reading = false;
}

static void real_keypad_read_cb(lv_indev_t * indev, lv_indev_data_t * data)
{
    adapter_t * adapter = (adapter_t *)lv_indev_get_user_data(indev);
    if(adapter == NULL) return;
    data->key = adapter->common.real_keypad_key;
    data->state = adapter->common.real_keypad_pressed ? LV_INDEV_STATE_PRESSED
                                                      : LV_INDEV_STATE_RELEASED;
    adapter->common.real_keypad_reads++;
    data->continue_reading = false;
}

static lv_obj_t * hit_test(adapter_t * adapter, int32_t x, int32_t y)
{
    lv_point_t point = {x, y};
    lv_display_t * display = adapter->display;
    lv_obj_t * found =
        lv_indev_search_obj(lv_display_get_layer_sys(display), &point);
    if(found != NULL) return found;
    found = lv_indev_search_obj(lv_display_get_layer_top(display), &point);
    if(found != NULL) return found;
    found = lv_indev_search_obj(lv_display_get_screen_active(display), &point);
    if(found != NULL) return found;
    return lv_indev_search_obj(lv_display_get_layer_bottom(display), &point);
}

static void flush_cb(lv_display_t * display, const lv_area_t * area,
                     uint8_t * px_map)
{
    adapter_t * adapter = (adapter_t *)lv_display_get_user_data(display);
    if(adapter != NULL) {
        adapter->common.refresh_painted = true;
    }
    if(adapter != NULL && px_map != adapter->common.framebuffer) {
        uint32_t width = (uint32_t)lv_area_get_width(area);
        uint32_t height = (uint32_t)lv_area_get_height(area);
        for(uint32_t y = 0; y < height; y++) {
            size_t dst =
                ((size_t)(area->y1 + (int32_t)y) * adapter->common.width +
                 (size_t)area->x1) *
                4u;
            memcpy(adapter->common.framebuffer + dst,
                   px_map + (size_t)y * width * 4u, (size_t)width * 4u);
        }
    }
    lv_display_flush_ready(display);
}

size_t adapter_prim_state_size(void)
{
    return sizeof(struct adapter);
}

int adapter_prim_init(adapter_t * adapter, uint32_t width, uint32_t height,
                      bool real_input)
{
    adapter_common_t * common = &adapter->common;
    common->info.lvgl_version = LVGL_VERSION_STRING;
    common->info.lvgl_src = LVGL_SRC_PATH;
    common->info.adapter_name = "9x";

    lv_init();
    adapter->lvgl_initialized = true;

    lv_display_t * display = lv_display_create((int32_t)width, (int32_t)height);
    if(display == NULL) return -1;
    lv_display_set_user_data(display, adapter);
    lv_display_set_color_format(display, LV_COLOR_FORMAT_XRGB8888);
    lv_display_set_buffers(display, common->framebuffer, NULL,
                           (uint32_t)((size_t)width * height * 4u),
                           LV_DISPLAY_RENDER_MODE_FULL);
    lv_display_set_flush_cb(display, flush_cb);
    adapter->display = display;

    lv_indev_t * pointer = lv_indev_create();
    if(pointer == NULL) return -1;
    lv_indev_set_type(pointer, LV_INDEV_TYPE_POINTER);
    lv_indev_set_display(pointer, display);
    lv_indev_set_read_cb(pointer, pointer_read_cb);
    lv_indev_set_user_data(pointer, adapter);
    adapter->pointer = pointer;
    common->has_pointer = true;

    lv_indev_t * keypad = lv_indev_create();
    if(keypad == NULL) return -1;
    lv_indev_set_type(keypad, LV_INDEV_TYPE_KEYPAD);
    lv_indev_set_display(keypad, display);
    lv_indev_set_read_cb(keypad, keypad_read_cb);
    lv_indev_set_user_data(keypad, adapter);
    adapter->keypad = keypad;
    common->has_keypad = true;

    lv_indev_t * encoder = lv_indev_create();
    if(encoder == NULL) return -1;
    lv_indev_set_type(encoder, LV_INDEV_TYPE_ENCODER);
    lv_indev_set_display(encoder, display);
    lv_indev_set_read_cb(encoder, encoder_read_cb);
    lv_indev_set_user_data(encoder, adapter);
    adapter->encoder = encoder;
    common->has_encoder = true;

    if(real_input) {
        lv_indev_t * real_pointer = lv_indev_create();
        if(real_pointer == NULL) return -1;
        lv_indev_set_type(real_pointer, LV_INDEV_TYPE_POINTER);
        lv_indev_set_display(real_pointer, display);
        lv_indev_set_read_cb(real_pointer, real_pointer_read_cb);
        lv_indev_set_user_data(real_pointer, adapter);
        adapter->real_pointer = real_pointer;
        common->has_real_pointer = true;

        lv_indev_t * real_keypad = lv_indev_create();
        if(real_keypad == NULL) return -1;
        lv_indev_set_type(real_keypad, LV_INDEV_TYPE_KEYPAD);
        lv_indev_set_display(real_keypad, display);
        lv_indev_set_read_cb(real_keypad, real_keypad_read_cb);
        lv_indev_set_user_data(real_keypad, adapter);
        adapter->real_keypad = real_keypad;
        common->has_real_keypad = true;
    }

    return 0;
}

void adapter_prim_deinit(adapter_t * adapter)
{
    if(adapter->real_keypad != NULL) {
        lv_indev_delete(adapter->real_keypad);
        adapter->real_keypad = NULL;
    }
    if(adapter->real_pointer != NULL) {
        lv_indev_delete(adapter->real_pointer);
        adapter->real_pointer = NULL;
    }
    if(adapter->encoder != NULL) {
        lv_indev_delete(adapter->encoder);
        adapter->encoder = NULL;
    }
    if(adapter->keypad != NULL) {
        lv_indev_delete(adapter->keypad);
        adapter->keypad = NULL;
    }
    if(adapter->pointer != NULL) {
        lv_indev_delete(adapter->pointer);
        adapter->pointer = NULL;
    }
    if(adapter->display != NULL) {
        lv_display_delete(adapter->display);
        adapter->display = NULL;
    }
    if(adapter->lvgl_initialized) {
        lv_deinit();
        adapter->lvgl_initialized = false;
    }
}

void adapter_prim_read(adapter_t * adapter, adapter_indev_kind_t kind)
{
    lv_indev_t * indev = NULL;
    switch(kind) {
        case ADAPTER_INDEV_POINTER:
            indev = adapter->pointer;
            break;
        case ADAPTER_INDEV_KEYPAD:
            indev = adapter->keypad;
            break;
        case ADAPTER_INDEV_ENCODER:
            indev = adapter->encoder;
            break;
        case ADAPTER_INDEV_REAL_POINTER:
            indev = adapter->real_pointer;
            break;
        case ADAPTER_INDEV_REAL_KEYPAD:
            indev = adapter->real_keypad;
            break;
    }
    if(indev != NULL) lv_indev_read(indev);
}

void adapter_prim_hit(adapter_t * adapter, int32_t x, int32_t y,
                      char * hit_name, size_t hit_name_size, char * hit_class,
                      size_t hit_class_size)
{
    if(hit_name_size > 0) hit_name[0] = '\0';
    if(hit_class_size > 0) hit_class[0] = '\0';
    lv_obj_t * obj = hit_test(adapter, x, y);
    if(obj == NULL) return;

#if LVGL_VERSION_MAJOR == 9 && LVGL_VERSION_MINOR >= 2
    const char * name = lv_obj_get_name(obj);
    if(name != NULL) {
        snprintf(hit_name, hit_name_size, "%s", name);
    }
#endif

    const lv_obj_class_t * class_p = lv_obj_get_class(obj);
    if(class_p != NULL && class_p->name != NULL) {
        snprintf(hit_class, hit_class_size, "%s", class_p->name);
    }
}

void adapter_prim_refresh(adapter_t * adapter)
{
    if(adapter->display == NULL) return;
    lv_refr_now(adapter->display);
}

void adapter_prim_tick_inc(uint32_t ms)
{
    lv_tick_inc(ms);
}

void adapter_prim_timer_handler(void)
{
    lv_timer_handler();
}

static const char * event_code_name(uint32_t code)
{
#if LVGL_VERSION_MINOR >= 4
    const char * name = lv_event_code_get_name((lv_event_code_t)code);
    return name != NULL && name[0] != 0 ? name : NULL;
#else
    static const char * const names[] = {
        "LV_EVENT_ALL",
        "LV_EVENT_PRESSED",
        "LV_EVENT_PRESSING",
        "LV_EVENT_PRESS_LOST",
        "LV_EVENT_SHORT_CLICKED",
        "LV_EVENT_LONG_PRESSED",
        "LV_EVENT_LONG_PRESSED_REPEAT",
        "LV_EVENT_CLICKED",
        "LV_EVENT_RELEASED",
        "LV_EVENT_SCROLL_BEGIN",
        "LV_EVENT_SCROLL_THROW_BEGIN",
        "LV_EVENT_SCROLL_END",
        "LV_EVENT_SCROLL",
        "LV_EVENT_GESTURE",
        "LV_EVENT_KEY",
        "LV_EVENT_ROTARY",
        "LV_EVENT_FOCUSED",
        "LV_EVENT_DEFOCUSED",
        "LV_EVENT_LEAVE",
        "LV_EVENT_HIT_TEST",
        "LV_EVENT_INDEV_RESET",
        "LV_EVENT_COVER_CHECK",
        "LV_EVENT_REFR_EXT_DRAW_SIZE",
        "LV_EVENT_DRAW_MAIN_BEGIN",
        "LV_EVENT_DRAW_MAIN",
        "LV_EVENT_DRAW_MAIN_END",
        "LV_EVENT_DRAW_POST_BEGIN",
        "LV_EVENT_DRAW_POST",
        "LV_EVENT_DRAW_POST_END",
        "LV_EVENT_DRAW_TASK_ADDED",
        "LV_EVENT_VALUE_CHANGED",
        "LV_EVENT_INSERT",
        "LV_EVENT_REFRESH",
        "LV_EVENT_READY",
        "LV_EVENT_CANCEL",
        "LV_EVENT_CREATE",
        "LV_EVENT_DELETE",
        "LV_EVENT_CHILD_CHANGED",
        "LV_EVENT_CHILD_CREATED",
        "LV_EVENT_CHILD_DELETED",
        "LV_EVENT_SCREEN_UNLOAD_START",
        "LV_EVENT_SCREEN_LOAD_START",
        "LV_EVENT_SCREEN_LOADED",
        "LV_EVENT_SCREEN_UNLOADED",
        "LV_EVENT_SIZE_CHANGED",
        "LV_EVENT_STYLE_CHANGED",
        "LV_EVENT_LAYOUT_CHANGED",
        "LV_EVENT_GET_SELF_SIZE",
        "LV_EVENT_INVALIDATE_AREA",
        "LV_EVENT_RESOLUTION_CHANGED",
        "LV_EVENT_COLOR_FORMAT_CHANGED",
        "LV_EVENT_REFR_REQUEST",
        "LV_EVENT_REFR_START",
        "LV_EVENT_REFR_READY",
        "LV_EVENT_RENDER_START",
        "LV_EVENT_RENDER_READY",
        "LV_EVENT_FLUSH_START",
        "LV_EVENT_FLUSH_FINISH",
        "LV_EVENT_FLUSH_WAIT_START",
        "LV_EVENT_FLUSH_WAIT_FINISH",
        "LV_EVENT_VSYNC",
    };
    if(code < sizeof(names) / sizeof(names[0])) return names[code];
    return NULL;
#endif
}

static const char * object_class_name(const lv_obj_t * obj)
{
    const lv_obj_class_t * class_p = lv_obj_get_class(obj);
    if(class_p == NULL) return "";
#if LVGL_VERSION_MAJOR == 9 && LVGL_VERSION_MINOR >= 4
    return class_p->name != NULL ? class_p->name : "";
#else
    static const struct {
        const char * short_name;
        const char * long_name;
    } aliases[] = {
        {"obj", "lv_obj"},           {"btn", "lv_button"},
        {"label", "lv_label"},       {"image", "lv_image"},
        {"slider", "lv_slider"},     {"bar", "lv_bar"},
        {"arc", "lv_arc"},           {"checkbox", "lv_checkbox"},
        {"switch", "lv_switch"},     {"textarea", "lv_textarea"},
        {"dropdown", "lv_dropdown"}, {"roller", "lv_roller"},
        {"table", "lv_table"},       {"chart", "lv_chart"},
        {"list", "lv_list"},         {"spinner", "lv_spinner"},
        {"keyboard", "lv_keyboard"},
    };
    const char * name = class_p->name != NULL ? class_p->name : "";
    for(size_t index = 0; index < sizeof(aliases) / sizeof(aliases[0]);
        index++) {
        if(strcmp(name, aliases[index].short_name) == 0) {
            return aliases[index].long_name;
        }
    }
    return name;
#endif
}

static int8_t read_object_checked(const lv_obj_t * obj)
{
#if LV_USE_CHECKBOX
    if(lv_obj_check_type(obj, &lv_checkbox_class)) {
        return lv_obj_has_state(obj, LV_STATE_CHECKED) ? 1 : 0;
    }
#endif
#if LV_USE_SWITCH
    if(lv_obj_check_type(obj, &lv_switch_class)) {
        return lv_obj_has_state(obj, LV_STATE_CHECKED) ? 1 : 0;
    }
#endif
    return -1;
}

static void read_object_text(const lv_obj_t * obj, adapter_object_t * out)
{
    if(lv_obj_check_type(obj, &lv_label_class)) {
        out->text = lv_label_get_text(obj);
    }
#if LV_USE_CHECKBOX
    else if(lv_obj_check_type(obj, &lv_checkbox_class)) {
        out->text = lv_checkbox_get_text(obj);
    }
#endif
#if LV_USE_TEXTAREA
    else if(lv_obj_check_type(obj, &lv_textarea_class)) {
        out->text = lv_textarea_get_text(obj);
    }
#endif
}

static void read_object_value(const lv_obj_t * obj, adapter_object_t * out)
{
#if LV_USE_SLIDER
    if(lv_obj_check_type(obj, &lv_slider_class)) {
        out->value = lv_slider_get_value(obj);
        return;
    }
#endif
#if LV_USE_BAR
    if(lv_obj_check_type(obj, &lv_bar_class)) {
        out->value = lv_bar_get_value(obj);
        return;
    }
#endif
#if LV_USE_ARC
    if(lv_obj_check_type(obj, &lv_arc_class)) {
        out->value = lv_arc_get_value(obj);
        return;
    }
#endif
}

static void read_object_events(const lv_obj_t * obj, adapter_object_t * out)
{
    uint32_t total = lv_obj_get_event_count((lv_obj_t *)obj);
    out->event_count = total;
    uint32_t limit =
        total < ADAPTER_MAX_EVENTS ? total : (uint32_t)ADAPTER_MAX_EVENTS;
    for(uint32_t index = 0; index < limit; index++) {
        lv_event_dsc_t * dsc = lv_obj_get_event_dsc((lv_obj_t *)obj, index);
        if(dsc == NULL) continue;
        adapter_event_t * event = &out->events[index];
        event->cb = (uintptr_t)lv_event_dsc_get_cb(dsc);
        event->user_data = (uintptr_t)lv_event_dsc_get_user_data(dsc);
#if LVGL_VERSION_MAJOR == 9 && LVGL_VERSION_MINOR >= 4
        event->code = (int32_t)dsc->filter;
#else
        event->code = (int32_t)dsc->filter;
#endif
        event->code_name = event_code_name((uint32_t)event->code);
    }
}

typedef struct {
    adapter_object_fn visit;
    void * user;
    int32_t index;
} walk_state_t;

static void walk_object(const lv_obj_t * obj, int32_t parent,
                        walk_state_t * state);

static void walk_children(const lv_obj_t * obj, int32_t parent,
                          walk_state_t * state)
{
    uint32_t count = lv_obj_get_child_count(obj);
    for(uint32_t child = 0; child < count; child++) {
        walk_object(lv_obj_get_child(obj, (int32_t)child), parent, state);
    }
}

static void walk_object(const lv_obj_t * obj, int32_t parent,
                        walk_state_t * state)
{
    if(obj == NULL || state->visit == NULL) return;

    adapter_object_t item;
    memset(&item, 0, sizeof(item));
    item.parent = parent;
    item.klass = object_class_name(obj);
#if LVGL_VERSION_MAJOR == 9 && LVGL_VERSION_MINOR >= 2
    item.name = lv_obj_get_name(obj);
#endif
    lv_area_t coords;
    lv_obj_get_coords(obj, &coords);
    item.rect[0] = (int32_t)coords.x1;
    item.rect[1] = (int32_t)coords.y1;
    item.rect[2] = (int32_t)(coords.x2 - coords.x1 + 1);
    item.rect[3] = (int32_t)(coords.y2 - coords.y1 + 1);
    item.visible = lv_obj_is_visible(obj) ? true : false;
    item.value = -1;
    item.checked = read_object_checked(obj);
    read_object_text(obj, &item);
    read_object_value(obj, &item);
    read_object_events(obj, &item);

    int32_t self = state->index++;
    state->visit(&item, state->user);
    walk_children(obj, self, state);
}

static void walk_layer(lv_obj_t * layer, walk_state_t * state)
{
    if(layer != NULL) walk_children(layer, -1, state);
}

bool adapter_prim_objects_walk(adapter_t * adapter, bool include_overlays,
                               adapter_object_fn visit, void * user)
{
    if(adapter == NULL || adapter->display == NULL || visit == NULL) {
        return false;
    }
    walk_state_t state = {visit, user, 0};
    lv_obj_t * screen = lv_display_get_screen_active(adapter->display);
    if(screen != NULL) walk_object(screen, -1, &state);
    if(include_overlays) {
        walk_layer(lv_display_get_layer_top(adapter->display), &state);
        walk_layer(lv_display_get_layer_sys(adapter->display), &state);
    }
    return true;
}

uintptr_t adapter_prim_module_base(void)
{
    return 0;
}

int adapter_prim_png_decode(const unsigned char * data, size_t size,
                            const char * path, unsigned char ** pixels,
                            uint32_t * width, uint32_t * height)
{
    *pixels = NULL;
    *width = 0;
    *height = 0;

    unsigned char * decoded_ptr = NULL;
    unsigned png_width = 0;
    unsigned png_height = 0;
    unsigned error =
        lodepng_decode32(&decoded_ptr, &png_width, &png_height, data, size);
    if(error != 0 || decoded_ptr == NULL) {
        fprintf(stderr, "[engine] cannot decode reference %s: %s\n", path,
                lodepng_error_text(error));
        if(decoded_ptr != NULL) {
            lv_draw_buf_destroy((lv_draw_buf_t *)decoded_ptr);
        }
        return -1;
    }

    lv_draw_buf_t * decoded = (lv_draw_buf_t *)decoded_ptr;
    size_t pixel_count = (size_t)png_width * png_height;
    uint8_t * packed = (uint8_t *)malloc(pixel_count * 4u);
    if(packed == NULL || decoded->data == NULL ||
       decoded->header.stride < (uint32_t)png_width * 4u) {
        free(packed);
        lv_draw_buf_destroy(decoded);
        return -1;
    }
    for(unsigned y = 0; y < png_height; y++) {
        const uint8_t * row =
            decoded->data + (size_t)y * decoded->header.stride;
        for(unsigned x = 0; x < png_width; x++) {
            size_t out = ((size_t)y * png_width + x) * 4u;
            packed[out + 0u] = row[x * 4u + 2u];
            packed[out + 1u] = row[x * 4u + 1u];
            packed[out + 2u] = row[x * 4u + 0u];
            packed[out + 3u] = 0u;
        }
    }
    lv_draw_buf_destroy(decoded);
    *pixels = packed;
    *width = png_width;
    *height = png_height;
    return 0;
}
