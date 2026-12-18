for category in passing receiving rushing scrimmage scoring; do
    echo "========== $category =========="
    for year in {1970..2025}; do
        head -n 1 "data/$year/$category/${year}_${category}.csv"
    done | sort | uniq -c
    echo
done
