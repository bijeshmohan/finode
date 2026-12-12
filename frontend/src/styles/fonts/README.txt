Inter, by Rasmus Andersson (https://rsms.me/inter/).
Licensed under the SIL Open Font License 1.1: https://openfontlicense.org
Source: https://github.com/google/fonts/tree/main/ofl/inter (Inter[opsz,wght].ttf; served here so the app does not depend on
a third party for its look)

inter.woff2: weight cut to 400-700 with fontTools varLib.instancer (optical size kept variable), then
pyftsubset --flavor=woff2 --no-hinting to the Latin range plus the rupee sign (U+20B9), keeping the features kern, liga,
calt, ccmp, locl, tnum, pnum, case, cv11, ss01, ss02, frac, numr, dnom, mark and mkmk. The app uses tnum (tabular
figures) for every amount.
