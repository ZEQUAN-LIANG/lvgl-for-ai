#ifndef OBJECTS_H
#define OBJECTS_H

#include "adapter.h"

#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>

#define OBJECTS_FILE      "objects.ndjson"
#define OBJECTS_SCHEMA    "lvgl-verify-loop-objects-v1"
#define OBJECTS_MAX_COUNT 512u
#define OBJECTS_MAX_PATH  255u
#define OBJECTS_MAX_NAME  ADAPTER_NAME_SIZE
#define OBJECTS_MAX_CLASS ADAPTER_CLASS_SIZE
#define OBJECTS_MAX_TEXT  128u

typedef struct {
    FILE * out;
    bool enabled;
    bool truncated;
} objects_t;

bool objects_open(objects_t * objects, const char * session_dir, bool record);

void objects_write_frame(objects_t * objects, adapter_t * adapter,
                         long frame_no, uint32_t t_ms);

void objects_close(objects_t * objects);

#endif
