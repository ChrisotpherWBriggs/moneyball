printf "%-6s %9s %9s %9s %11s %9s\n" \
    "YEAR" "PASSING" "RECEIVING" "RUSHING" "SCRIMMAGE" "SCORING"

for year in {1970..2025}; do
    printf "%-6s" "$year"

    for category in passing receiving rushing scrimmage scoring; do
        file="data/$year/$category/${year}_${category}.csv"
        count=$(awk 'END {print NR-1}' "$file")
        printf " %9d" "$count"
    done

    printf "\n"
done
