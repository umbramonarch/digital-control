#ifndef FAULT_FSM_TABLE_H
#define FAULT_FSM_TABLE_H

#define OCP_STATE_COUNT 8
#define OCP_BAND_COUNT 5
#define OCP_DETECT_TICKS 10
#define OCP_SAMPLE_PERIOD_S 1e-05

typedef enum {
    OCP_STATE_SOFT_START = 0,
    OCP_STATE_NORMAL = 1,
    OCP_STATE_DETECT = 2,
    OCP_STATE_CLASSIFY = 3,
    OCP_STATE_PHASE1 = 4,
    OCP_STATE_PHASE2 = 5,
    OCP_STATE_PHASE3 = 6,
    OCP_STATE_LATCHED = 7
} OcpFsmState;

typedef enum {
    OCP_BAND_BELOW_RELEASE = 0,
    OCP_BAND_HYSTERESIS = 1,
    OCP_BAND_CLASS_3 = 2,
    OCP_BAND_CLASS_2 = 3,
    OCP_BAND_CLASS_1 = 4
} OcpInputBand;

typedef struct {
    int next_state;
    int timer_required;
    int fault_class_out;
} OcpFsmCell;

static const int OCP_STATE_PWM_ENABLED[OCP_STATE_COUNT] = {1, 1, 1, 1, 1, 1, 1, 0};
static const double OCP_STATE_IREF_A[OCP_STATE_COUNT] = {0.0, 0.0, 0.0, 0.0, 120.0, 60.0, 30.0, 0.0};
static const double OCP_STATE_DURATION_S[OCP_STATE_COUNT] = {0.003, 0, 0.0001, 1e-05, 0.015, 0.03, 0.5, 60};

static const OcpFsmCell OCP_FSM_TABLE[OCP_STATE_COUNT][OCP_BAND_COUNT] = {
    {{1, 1, 0}, {1, 1, 0}, {2, 0, 0}, {2, 0, 0}, {2, 0, 0}},
    {{1, 0, -1}, {1, 0, -1}, {2, 0, 0}, {2, 0, 0}, {2, 0, 0}},
    {{1, 0, 0}, {3, 1, 0}, {3, 1, 0}, {3, 1, 0}, {3, 1, 0}},
    {{6, 0, 3}, {6, 0, 3}, {6, 0, 3}, {5, 0, 2}, {4, 0, 1}},
    {{5, 1, -1}, {5, 1, -1}, {5, 1, -1}, {5, 1, -1}, {5, 1, -1}},
    {{6, 1, -1}, {6, 1, -1}, {6, 1, -1}, {6, 1, -1}, {6, 1, -1}},
    {{7, 1, -1}, {7, 1, -1}, {7, 1, -1}, {7, 1, -1}, {7, 1, -1}},
    {{0, 1, 0}, {0, 1, 0}, {0, 1, 0}, {0, 1, 0}, {0, 1, 0}}
};

#endif
