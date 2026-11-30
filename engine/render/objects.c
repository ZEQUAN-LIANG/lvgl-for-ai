#include "objects.h"

#include "json.h"

#include <errno.h>
#include <string.h>

typedef struct {
    FILE * out;
    bool overflow;
    long emitted;
    char paths[OBJECTS_MAX_COUNT][OBJECTS_MAX_PATH + 1];
} writer_t;
static void write_nullable_string(FILE * out, const char * value)
{
    if(value == NULL) {
        fputs("null", out);
        return;
    }
    json_write_string(out, value);
}

static void write_event(FILE * out, const adapter_event_t * event)
{
    fprintf(out, "{\"code\":%ld,\"code_name\":", (long)event->code);
    if(event->code_name == NULL) {
        fputs("null", out);
    }
    else if(strncmp(event->code_name, "LV_", 3) == 0) {
        json_write_string(out, event->code_name);
    }
    else {
        char normalized[64];
        snprintf(normalized, sizeof(normalized), "LV_%s", event->code_name);
        json_write_string(out, normalized);
    }
    fprintf(out, ",\"cb\":\"0x%llx\",\"user_data\":\"0x%llx\"}",
            (unsigned long long)event->cb,
            (unsigned long long)event->user_data);
}

static void write_optional_int(FILE * out, int32_t value)
{
    if(value < 0) {
        fputs("null", out);
        return;
    }
    fprintf(out, "%ld", (long)value);
}

static void write_optional_bool(FILE * out, int8_t value)
{
    if(value < 0) {
        fputs("null", out);
        return;
    }
    fputs(value != 0 ? "true" : "false", out);
}

static void build_path(const adapter_object_t * object, long index,
                       writer_t * writer, char * out, size_t out_size)
{
    char segment[ADAPTER_NAME_SIZE];
    if(object->name != NULL && object->name[0] != '\0') {
        snprintf(segment, sizeof(segment), "%s", object->name);
    }
    else {
        const char * klass = object->klass != NULL && object->klass[0] != '\0'
                                 ? object->klass
                                 : "lv_obj";
        snprintf(segment, sizeof(segment), "%s#%ld", klass, index);
    }
    if(object->parent < 0 || (long)object->parent >= index) {
        snprintf(out, out_size, "%s", segment);
        return;
    }
    snprintf(out, out_size, "%s/%s", writer->paths[object->parent], segment);
}

static void visit(const adapter_object_t * object, void * user)
{
    writer_t * writer = (writer_t *)user;
    if(writer->emitted >= (long)OBJECTS_MAX_COUNT ||
       object->parent >= (int32_t)OBJECTS_MAX_COUNT) {
        writer->overflow = true;
        return;
    }

    long index = writer->emitted++;
    if(index > 0) fputc(',', writer->out);
    char path[OBJECTS_MAX_PATH + 1];
    build_path(object, index, writer, path, sizeof(path));
    snprintf(writer->paths[index], sizeof(writer->paths[index]), "%s", path);

    fprintf(writer->out, "{\"i\":%ld,\"parent\":%ld,\"path\":", index,
            (long)object->parent);
    write_nullable_string(writer->out, path);
    fputs(",\"klass\":", writer->out);
    write_nullable_string(writer->out,
                          object->klass != NULL ? object->klass : "lv_obj");
    fprintf(writer->out, ",\"rect\":[%ld,%ld,%ld,%ld],\"visible\":%s,",
            (long)object->rect[0], (long)object->rect[1], (long)object->rect[2],
            (long)object->rect[3], object->visible ? "true" : "false");
    fputs("\"name\":", writer->out);
    write_nullable_string(writer->out, object->name);
    fputs(",\"text\":", writer->out);
    write_nullable_string(writer->out, object->text);
    fputs(",\"value\":", writer->out);
    write_optional_int(writer->out, object->value);
    fputs(",\"checked\":", writer->out);
    write_optional_bool(writer->out, object->checked);

    long event_count = (long)object->event_count;
    if(event_count > (long)ADAPTER_MAX_EVENTS) {
        event_count = (long)ADAPTER_MAX_EVENTS;
        writer->overflow = true;
    }
    fputs(",\"events\":[", writer->out);
    for(long event = 0; event < event_count; event++) {
        if(event > 0) fputc(',', writer->out);
        write_event(writer->out, &object->events[event]);
    }
    fputs("]}", writer->out);
}

bool objects_open(objects_t * objects, const char * session_dir, bool record)
{
    if(objects == NULL) return false;
    memset(objects, 0, sizeof(*objects));
    if(!record || session_dir == NULL) return true;

    char path[2048];
    snprintf(path, sizeof(path), "%s/%s", session_dir, OBJECTS_FILE);
    objects->out = fopen(path, "w");
    if(objects->out == NULL) {
        int saved = errno;
        fprintf(stderr, "[engine] cannot write %s: %s\n", path,
                strerror(saved));
        return false;
    }
    objects->enabled = true;
    return true;
}

void objects_write_frame(objects_t * objects, adapter_t * adapter,
                         long frame_no, uint32_t t_ms)
{
    if(objects == NULL || !objects->enabled || objects->out == NULL) return;

    writer_t writer;
    memset(&writer, 0, sizeof(writer));
    writer.out = objects->out;

    fprintf(writer.out,
            "{\"schema\":\"%s\",\"frame_no\":%ld,\"t_ms\":%lu,\"objects\":[",
            OBJECTS_SCHEMA, frame_no, (unsigned long)t_ms);
    adapter_objects_walk(adapter, true, visit, &writer);
    fprintf(writer.out,
            "],\"object_count\":%ld,\"objects_truncated\":%s,"
            "\"events_truncated\":%s}\n",
            writer.emitted, writer.overflow ? "true" : "false",
            writer.overflow ? "true" : "false");
    fflush(writer.out);
}

void objects_close(objects_t * objects)
{
    if(objects == NULL) return;
    if(objects->out != NULL) {
        fflush(objects->out);
        fclose(objects->out);
    }
    memset(objects, 0, sizeof(*objects));
}
