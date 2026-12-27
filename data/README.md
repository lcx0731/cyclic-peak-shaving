# Appliance readings

[Appliances Energy Prediction](https://doi.org/10.24432/C5VC8G), Luis Candanedo
(2017), UCI Machine Learning Repository. The source and this adapted CSV
are licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

`appliances.csv` uses only `date` and `Appliances` from the
[UCI archive](https://archive.ics.uci.edu/static/public/374/appliances+energy+prediction.zip).
Six consecutive ten-minute readings are placed in each row. The hour label
uses the source clock without timezone conversion. Columns `wh_00` through
`wh_50` contain integer watt-hours at the corresponding minute labels. One
final reading at 2016-05-27 18:00 is omitted to retain only complete hours.
The lighting column and all other variables are excluded.

Run the preparation command in the [project instructions](../README.md) to
rebuild the file. The preparation script checks the source archive digest
and timestamp spacing before writing.
