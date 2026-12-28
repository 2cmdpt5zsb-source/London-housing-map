#!/bin/bash
# Streams each yearly Price Paid file and keeps only the columns and postcode areas needed.
mkdir -p "$1/pp" && cd "$1/pp"   # usage: get_price_paid.sh <work dir>
for y in 2026 2025 2024 2023 2022 2021 2020 2019 2018 2017 2016 2015; do
  for try in 1 2 3; do
    curl -sS -L -m 900 "http://prod1.publicdata.landregistry.gov.uk.s3-website-eu-west-1.amazonaws.com/pp-$y.csv" \
     | python3 -c '
import csv,sys,re
keep=set("E EC N NW SE SW W WC BR CR DA EN HA IG KT RM SM TW UB WD TN CM SL GU RG AL LU SG HP SS ME RH BN CB MK PO SO OX CT".split())
w=csv.writer(sys.stdout); n=0
for r in csv.reader(sys.stdin):
    n+=1
    pc=r[3]; m=re.match(r"[A-Z]+",pc)
    if m and m.group(0) in keep: w.writerow([r[1],r[2][:10],pc,r[4],r[5],r[6],r[7],r[8],r[9],r[14]])
sys.stderr.write("rows %d\n"%n)
' > pp-$y.csv.tmp 2> pp-$y.log && [ "$(grep -c rows pp-$y.log)" = 1 ] && mv pp-$y.csv.tmp pp-$y.csv && break
    sleep 5
  done
  echo "$y $(wc -l < pp-$y.csv 2>/dev/null) $(cat pp-$y.log)"
done
echo ALLDONE
