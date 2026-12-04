"""Gộp các khung YOLO nhận cùng một xe mô hình."""


def deduplicate_detections(detections, iou_threshold=0.5, containment_threshold=0.8):
    """Giữ khung có confidence cao nhất; không gộp hai xe chỉ đứng cạnh nhau.

    Mỗi detection là (x1, y1, x2, y2, confidence, lane).
    """
    kept = []
    for candidate in sorted(detections, key=lambda item: item[4], reverse=True):
        x1, y1, x2, y2 = candidate[:4]
        area = (x2 - x1) * (y2 - y1)
        duplicate = False

        for existing in kept:
            ex1, ey1, ex2, ey2 = existing[:4]
            intersection = max(0, min(x2, ex2) - max(x1, ex1)) * max(
                0, min(y2, ey2) - max(y1, ey1)
            )
            if not intersection:
                continue

            existing_area = (ex2 - ex1) * (ey2 - ey1)
            iou = intersection / (area + existing_area - intersection)
            containment = intersection / min(area, existing_area)
            centers_close = (
                abs((x1 + x2) - (ex1 + ex2)) <= 0.7 * max(x2 - x1, ex2 - ex1)
                and abs((y1 + y2) - (ey1 + ey2)) <= 0.7 * max(y2 - y1, ey2 - ey1)
            )
            if iou >= iou_threshold or (containment >= containment_threshold and centers_close):
                duplicate = True
                break

        if not duplicate:
            kept.append(candidate)

    return kept
