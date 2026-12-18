for year in 1973 1996 2002 2013 2015 2016; do
    echo "========== $year =========="
    file="data/$year/scoring/${year}_scoring.csv"

    head -n 1 "$file"

    grep -E "Floyd Rice|Keenan McCardell|Willie Jackson|Eddie George|Steve McNair|Andre Brown|Stephone Anthony|Eric Berry|Dwayne Harris" "$file"

    echo
done
