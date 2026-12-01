# EInkBench

EInkBench reviews camera photos of a display cleared to white after different refresh tests. Start with the labeled synthetic practice sequence or bring your settled white reference and one or more refresh captures.

```sh
./start.sh
```

Open http://127.0.0.1:19896/. Docker Compose keeps your batches in a dedicated named volume. Use `./start.sh stop` to stop the service and `INKBENCH_PORT` to pick another localhost port.

1. Import the settled white photo. Under Capture, add each photo with its previous pattern, elapsed milliseconds and trial number. Use a fixed camera and equal pixel dimensions.
2. Select an active capture and switch between its original, the reference and the signed residual map. Use **Add zone** and click two opposite corners. Use **Probe pixel** to read the original RGB values, original coordinates and signed luminance difference.
3. Read signed mean, absolute 95th percentile and the areas above the threshold in both directions. The plot tracks absolute P95 by previous pattern, trial and zone. Click a wait entry to inspect its capture.
4. Set the preferred wait for the next capture and save the setup. Save a report to retain the inputs and measurement settings at that time. Open a report to download its CSV, residual map and the selected original capture.
5. Open the photo preparation workspace to align or clean a separate photo set, then use its result to start a new reference batch. The prepared result's source record stays with the reference.
6. From a saved report, **Issue card** prints the warranty card that travels with the display. The factory keeps every photo and the full report; the card only carries identification (sample, photo, inspection zone, threshold, sampled row and eight column positions) plus exactly two evidence lines, each naming a continuous run of point numbers and the number of dark afterimage points in it. A point counts as dark when the reference luminance exceeds the capture by at least the report's own threshold, sampled on the zone's central row at eight equally spaced, floored columns (both ends included). The two lines are chosen as a longest dark-free run (so a normal screen can be released) and the shortest run containing every dark point (the precise evidence for a real defect); the stored counts never uniquely reconstruct all eight points.
7. In after-sales, open a card from the report list, choose any continuous point run inside one of the two printed ranges and the dark points allowed there. The decision uses the card alone and never opens an archived photo: release when every pattern compatible with the two lines is within the allowance, accept the claim when every compatible pattern exceeds it, and return the unit to the factory for the original photo when both are possible. The response states the minimum and maximum dark counts that can be determined for the chosen run.

A single image can contain up to four million pixels with sides from 8 to 4096 pixels. Import accepts opaque single-frame PNG and JPEG files up to 14 MiB and records the EXIF-oriented image. Each batch holds up to sixteen captures and eight zones. The camera-space residual assumes equal crop, alignment, exposure and illumination across the batch. Its DN measurements use 8-bit display luminance values. The practice sequence is generated and labeled synthetic. It illustrates the workflow without representing the performance of a physical display.
