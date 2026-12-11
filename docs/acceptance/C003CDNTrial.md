# C003 CDN trial — first live raster

Operator receipt at candidate `1c8bc484b750385c995dde7629bb8f14b6312022` (3/3 CI), deployed product unchanged at 95de012. 109 image rows, Google 40/40 syntax admitted, Bing engine contribution 1/70 admitted (merged Google CDN result), 69 unknown_cdn_or_path. Bing CDN not sampled, not an acquisition failure. Google CDN one raster success: JPEG 2084 bytes, 1736 ms, TTL 60 seconds. Two searches 478/360 ms, zero unresponsive engines, no retained CSE 429 before or after. Text CSE not separately tested. All four invariants true.

Resource sampler: seven samples, 2576 ms, 500 ms interval; 22.27% mean guest CPU busy, 30.16% sampled peak, zero sampled iowait, minimum MemAvailable 4791 MiB (4805 before, 4804 after), swap free 1274 MiB minimum, disk free 16984 MiB; CPU some PSI avg10 maximum 0.65%, memory/I/O zero. These are aggregate guest observations, not thumbnail process metrics or a throughput guarantee.

Next hypothesis: documented Bing CDN path ID form /th/id/OIP.<id> on th.bing.com and tse hosts, distinct from legacy /th?id=OIP.<id>. See product design notes. No provider retry without this changed hypothesis; HTTP route remains disabled.
