# BTS cleaning report

| Step | Rows before | Rows after | Removed | Note |
| --- | ---: | ---: | ---: | --- |
| 1. Keep departures from 12 study airports | 547,271 | 183,524 | 363,747 |  |
| 2a. Drop exact duplicate rows | 183,524 | 183,524 | 0 |  |
| 2b. Drop duplicate flight keys | 183,524 | 183,524 | 0 | same date/airline/flight/origin/time |
| 3. Move cancelled/diverted to separate file | 183,524 | 175,539 | 7,985 |  |
| 4. Drop rows missing schedule/delay/route | 175,539 | 175,539 | 0 |  |
| 5a. Drop non-positive distance/duration | 175,539 | 175,539 | 0 |  |
| 5b. Drop DepDelay outside [-90, 1500] min | 175,539 | 175,535 | 4 | data-entry errors |
| 5c. Set TaxiOut outside [1, 240] to missing | 175,535 | 175,535 | 0 | 0 values |
| 6. Fix types, 2400 -> 23:59, derive hour/congestion | 175,535 | 175,535 | 0 | 0 missing tail numbers kept |
| 7. Fill delay-cause minutes with 0 when not reported | 175,535 | 175,535 | 0 | outcome columns only |
| 8. Create label y_dep15 = DepDelay >= 15 | 175,535 | 175,535 | 0 | 0 mismatches with BTS DepDel15 |

## Result

- Raw rows loaded: 547,271
- Clean completed flights: 175,535
- Cancelled/diverted (separate file): 7,985
- Overall delay rate (dep >= 15 min): 24.7%

## Per airport

| Origin   |   flights |   delay_rate |   mean_dep_delay |   mean_taxi_out |
|:---------|----------:|-------------:|-----------------:|----------------:|
| ATL      |     25962 |        0.207 |           12.184 |          16.429 |
| DFW      |     22808 |        0.298 |           20.66  |          20.641 |
| DEN      |     22309 |        0.281 |           16.376 |          17.84  |
| ORD      |     18814 |        0.285 |           23.182 |          24.988 |
| PHX      |     15029 |        0.205 |           11.701 |          15.904 |
| LGA      |     12086 |        0.212 |           13.872 |          23.114 |
| SEA      |     10689 |        0.258 |           16.249 |          19.124 |
| MIA      |      9910 |        0.307 |           20.084 |          22.649 |
| BOS      |      9775 |        0.228 |           15.937 |          22.046 |
| SFO      |      9534 |        0.218 |           13.754 |          19.801 |
| EWR      |      9442 |        0.205 |           12.253 |          22     |
| JFK      |      9177 |        0.214 |           13.9   |          24.439 |

## Columns

- Features (known before departure): FlightDate, Month, DayOfWeek, dep_hour, Reporting_Airline, Tail_Number, Origin, Dest, CRSElapsedTime, Distance, sched_deps_same_hour
- Label: y_dep15
- Outcomes (NEVER model inputs; label/fuel analysis only): DepTime, DepDelay, TaxiOut, TaxiIn, ArrDelay, CarrierDelay, WeatherDelay, NASDelay, SecurityDelay, LateAircraftDelay
