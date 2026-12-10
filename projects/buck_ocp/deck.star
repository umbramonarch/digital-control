DECK = {
    "schema_version": 1,
    "title": "Non-Synchronous Buck OCP — Digital Control Design",
    "theme": "datasheet",
    "slides": [
        {
            "id": "concept",
            "title": "01 Concept & Spec",
            "feature": "spec_sheet",
            "config": {},
        },
        {
            "id": "sizing",
            "title": "02 Sizing & Losses",
            "feature": "sizing",
            "config": {},
        },
        {
            "id": "open_loop_ideal",
            "title": "03 Open-Loop Ideal",
            "feature": "transient",
            "config": {"control": "open_loop", "parts": "ideal"},
        },
        {
            "id": "loop_design",
            "title": "04 Loop Design & Bode",
            "feature": "loop_design",
            "config": {},
        },
        {
            "id": "closed_loop_ideal",
            "title": "05 Closed-Loop Ideal",
            "feature": "transient",
            "config": {"control": "firmware", "parts": "ideal"},
        },
        {
            "id": "components",
            "title": "06 Component Selection",
            "feature": "component_selection",
            "config": {},
        },
        {
            "id": "closed_loop_real",
            "title": "07 Closed-Loop Non-Ideal",
            "feature": "transient",
            "config": {"control": "firmware", "parts": "selected"},
        },
        {
            "id": "mission",
            "title": "08 25 °C vs 70 °C Mission",
            "feature": "mission_profile",
            "config": {"temperatures_c": [25.0, 70.0]},
        },
        {
            "id": "verification",
            "title": "09 Verification Matrix",
            "feature": "verification",
            "config": {},
        },
    ],
}
