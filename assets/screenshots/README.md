# Screenshot Capture Guide

Use this guide to produce consistent, CV-quality visuals for the project README.

## File Names To Use

Place the files in this folder with exactly these names:

1. `01-3d-scene.png`
2. `02-manual-bond-assignment.png`

## Capture Checklist

- Use dark mode UI (default app style) for consistent branding.
- Keep browser zoom at 100%.
- Prefer a 16:9 viewport (for example 1600x900 or 1920x1080).
- Hide personal paths, usernames, or sensitive tokens before capture.
- Keep each screenshot focused on one feature.
- For terminal screenshots, enlarge font so metrics are easy to read.

## What Each Screenshot Should Show

### `01-3d-scene.png`
- Full app layout.
- 3D molecule scene visible.

### `02-manual-bond-assignment.png`
- Reactant stage active.
- At least one visible manual bond toggle (reactant or product).
- Clear indication you are in bond-editing workflow.

## Fast Commands You Can Use

From project root:

```bash
# Frontend
npm run dev

# Backend (new terminal)
cd backend
python main.py
```

Evaluator example:

```bash
cd parsing_durchgespielt
python evaluate_program.py --program openevolve_output_long_1000/best/best_program.py
```
