for year in {1970..2025}; do
    for category in opponent passing receiving rushing scoring scrimmage team; do
        dir="data/$year/$category"

        if [ ! -d "$dir" ]; then
            echo "MISSING DIRECTORY: $dir"
        elif ! find "$dir" -maxdepth 1 -type f -name '*.csv' -size +0c | grep -q .; then
            echo "MISSING DATA: $dir"
        fi
    done
done
