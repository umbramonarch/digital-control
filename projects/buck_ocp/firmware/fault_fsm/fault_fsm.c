#include "fault_fsm.h"
#include <math.h>

static int target_ticks_for_state(int state, double sample_period_s) {
    double dur = OCP_STATE_DURATION_S[state];
    if (dur <= 0.0 || sample_period_s <= 0.0) {
        return 0;
    }
    return (int)floor(dur / sample_period_s + 0.5);
}

void ocp_fsm_init(OcpFsmRegs* fsm) {
    fsm->state = OCP_STATE_SOFT_START;
    fsm->fault_class = 0;
    fsm->state_ticks = 0;
    fsm->detect_ticks = 0;
}

int ocp_fsm_step(OcpFsmRegs* fsm, OcpInputBand band, double sample_period_s) {
    int cur = fsm->state;
    int timer_expired = 0;
    int target_ticks = target_ticks_for_state(cur, sample_period_s);
    OcpFsmCell cell;
    int nxt;

    if (cur == OCP_STATE_DETECT) {
        if (fsm->detect_ticks + 1 >= OCP_DETECT_TICKS) {
            timer_expired = 1;
        }
    } else if (target_ticks > 0 && fsm->state_ticks + 1 >= target_ticks) {
        timer_expired = 1;
    }

    cell = OCP_FSM_TABLE[cur][(int)band];
    if (cell.next_state != cur && (!cell.timer_required || timer_expired)) {
        nxt = cell.next_state;
        fsm->state = nxt;
        if (cell.fault_class_out >= 0) {
            fsm->fault_class = cell.fault_class_out;
        }
        fsm->state_ticks = 0;
        fsm->detect_ticks = (nxt == OCP_STATE_DETECT) ? 1 : 0;
        return 1;
    }

    fsm->state_ticks += 1;
    if (cur == OCP_STATE_DETECT) {
        fsm->detect_ticks += 1;
    } else {
        fsm->detect_ticks = 0;
    }
    return 0;
}
