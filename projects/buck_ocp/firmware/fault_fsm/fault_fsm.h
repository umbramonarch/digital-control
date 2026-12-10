#ifndef BUCK_FAULT_FSM_H
#define BUCK_FAULT_FSM_H

#include "fault_fsm_table.h"

typedef struct {
    int state;
    int fault_class;
    int state_ticks;
    int detect_ticks;
} OcpFsmRegs;

void ocp_fsm_init(OcpFsmRegs* fsm);
int ocp_fsm_step(OcpFsmRegs* fsm, OcpInputBand band, double sample_period_s);

#endif
