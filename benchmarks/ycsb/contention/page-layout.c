/* Untimed DLMDB control. Link with the private --sync trace library.
 * Usage: page-layout NEW_DB_DIRECTORY ROWS GROUP_WIDTH CLUSTERED (0 or 1).
 * JAVELIN_WRITE_TRACE must name a new CSV file. */
#include "dlmdb.h"
#include "write_trace.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>

enum { GROUPS = 512, PERIOD = 64, ROW_BYTES = 1024, MAX_WIDTH = 8 };
static const char prefix[] = "javelin/row-tail/";
static MDB_dbi dbi;
struct edit { int id; char value[ROW_BYTES]; };
_Static_assert(GROUPS % PERIOD == 0, "Every tail must be folded");

static void check(int condition) {
    if (!condition) {
        fputs("Inconsistent page layout control\n", stderr);
        exit(1);
    }
}

static void ok(int rc) {
    if (rc) {
        fprintf(stderr, "DLMDB: %s\n", mdb_strerror(rc));
        exit(1);
    }
}

static void fill(char *value, int number) {
    memset(value, 'x', ROW_BYTES);
    memcpy(value, &number, sizeof number);
}

static void put(MDB_txn *txn, const char *key, void *value, size_t size) {
    MDB_val k = {strlen(key), (void *)key}, v = {size, value};
    ok(mdb_put(txn, dbi, &k, &v, 0));
}

static void store_row(MDB_txn *txn, int id, char *value) {
    char key[32];
    snprintf(key, sizeof key, "e/%08d", id);
    put(txn, key, value, ROW_BYTES);
}

static void verify(MDB_env *env, const int *expected, int rows) {
    MDB_txn *txn;
    ok(mdb_txn_begin(env, NULL, MDB_RDONLY, &txn));
    for (int i = 0; i < rows; i++) {
        char name[32], value[ROW_BYTES];
        snprintf(name, sizeof name, "e/%08d", i);
        MDB_val key = {strlen(name), name}, data;
        ok(mdb_get(txn, dbi, &key, &data));
        fill(value, expected[i]);
        check(data.mv_size == ROW_BYTES && !memcmp(data.mv_data, value, ROW_BYTES));
    }
    MDB_val key = {strlen(prefix), (void *)prefix}, data;
    MDB_cursor *cursor;
    ok(mdb_cursor_open(txn, dbi, &cursor));
    int rc = mdb_cursor_get(cursor, &key, &data, MDB_SET_RANGE);
    if (rc != MDB_NOTFOUND) {
        ok(rc);
        check(key.mv_size < strlen(prefix) || memcmp(key.mv_data, prefix, strlen(prefix)));
    }
    mdb_cursor_close(cursor);
    mdb_txn_abort(txn);
}

static void fold(MDB_txn *txn, int first, int width, struct edit edits[][MAX_WIDTH]) {
    /* Include the last group, the primary writes and tail deletion in one
     * transaction. Copy the borrowed value before mutating the tree. */
    for (int i = 0; i < PERIOD; i++) {
        char name[48];
        snprintf(name, sizeof name, "%s%020d", prefix, first + i);
        MDB_val key = {strlen(name), name}, data;
        struct edit copy[MAX_WIDTH];
        ok(mdb_get(txn, dbi, &key, &data));
        check(data.mv_size == width * sizeof *copy && !memcmp(data.mv_data, edits[i], data.mv_size));
        memcpy(copy, data.mv_data, data.mv_size);
        for (int j = 0; j < width; j++) store_row(txn, copy[j].id, copy[j].value);
        ok(mdb_del(txn, dbi, &key, NULL));
    }
}

int main(int argc, char **argv) {
    check(argc == 5 && getenv("JAVELIN_WRITE_TRACE"));
    int rows = atoi(argv[2]), width = atoi(argv[3]), clustered = atoi(argv[4]);
    check(rows > 0 && width >= 1 && width <= MAX_WIDTH && (clustered == 0 || clustered == 1));
    if (mkdir(argv[1], 0700)) { perror("create fresh store"); return 1; }
    int *expected = calloc(rows, sizeof *expected);
    check(expected != NULL);
    MDB_env *env;
    MDB_txn *txn;
    ok(mdb_env_create(&env));
    ok(mdb_env_set_mapsize(env, 1UL << 30));
    ok(mdb_env_open(env, argv[1], 0, 0600));
    ok(mdb_txn_begin(env, NULL, 0, &txn));
    ok(mdb_dbi_open(txn, NULL, 0, &dbi));
    char initial[ROW_BYTES];
    fill(initial, 0);
    for (int i = 0; i < rows; i++) store_row(txn, i, initial);
    put(txn, "javelin/header", initial, 300);
    ok(mdb_txn_commit(txn));
    MDB_stat stat;
    ok(mdb_env_stat(env, &stat));
    check(stat.ms_psize == 16384);

    m0_start();
    m0_origin(1);
    struct edit edits[PERIOD][MAX_WIDTH];
    unsigned seed = 7;
    for (int i = 0; i < GROUPS; i++) {
        m0_enter();
        ok(mdb_txn_begin(env, NULL, 0, &txn));
        struct edit *group = edits[i % PERIOD];
        for (int j = 0; j < width; j++) {
            seed = 1664525 * seed + 1013904223;
            int id = (seed >> 8) % rows;
            expected[id] = 1 + i * width + j;
            group[j].id = id;
            fill(group[j].value, expected[id]);
            if (!clustered) store_row(txn, id, group[j].value);
        }
        if (clustered) {
            char name[48];
            snprintf(name, sizeof name, "%s%020d", prefix, i);
            put(txn, name, group, width * sizeof *group);
            if ((i + 1) % PERIOD == 0) fold(txn, i + 1 - PERIOD, width, edits);
        }
        put(txn, "javelin/header", group[width - 1].value, 300);
        put(txn, "javelin/wal-applied", &i, sizeof i);
        ok(mdb_txn_commit(txn));
        m0_exit();
        if ((i + 1) % PERIOD == 0) verify(env, expected, rows);
    }
    m0_save();
    mdb_env_close(env);
    free(expected);
}
