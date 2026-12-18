for dir in data/*/recieving; do
    [ -d "$dir" ] || continue
    target="${dir%/*}/receiving"
    mkdir -p "$target"

    for file in "$dir"/*.csv; do
        [ -f "$file" ] || continue
        name="${file##*/}"
        mv -nv -- "$file" "$target/${name//recieving/receiving}"
    done

    rmdir "$dir"
done
