for category in receiving rushing scrimmage; do
    echo "========== 2008 $category =========="
    grep -F "Adam Jennings" \
        "data/2008/$category/2008_${category}.csv"

    echo "========== 2022 $category =========="
    grep -F "T.J. Hockenson" \
        "data/2022/$category/2022_${category}.csv"

    echo "========== 2025 $category =========="
    grep -F "D'Ernest Johnson" \
        "data/2025/$category/2025_${category}.csv"
done
