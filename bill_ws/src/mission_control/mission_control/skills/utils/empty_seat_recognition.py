try:
    import cv2
except ImportError:
    cv2 = None

try:
    from ultralytics import YOLO
except ImportError:
    YOLO = None

class EmptySeatRecognition:
    SEAT_DIVISIONS = {
        'couch': 3,
        'bench': 2,
        'chair': 1,
    }
    ALLOWED_INTERSECTION_PERCENTAGE = 0.2

    def __init__(self, model_path=None):
        self.model = None
        if model_path is not None:
            try:
                self.model = YOLO(model_path)
            except Exception:
                self.model = None

    def check_available_seats(self, result):
        return self.__filter_occupied_seats(result)

    def draw_seat_subdivisions(self, frame, seats_info):
        self.__draw_seat_subdivisions(frame, seats_info)

    def __filter_boxes(self, result):
        persons = []
        seats = []

        # Trata lista de ObjectBoundingBox (passada pela skill/node ROS)
        if isinstance(result, list):
            # Se for uma lista contendo o objeto de resultado do YOLO [Results]
            if len(result) > 0 and hasattr(result[0], 'boxes'):
                result = result[0]
            else:
                for item in result:
                    if hasattr(item, 'name') and item.name is not None:
                        class_name = str(item.name).lower().strip()
                        bbox = [float(item.x1), float(item.y1), float(item.x2), float(item.y2)]
                    elif isinstance(item, dict):
                        class_name = str(item.get('name', '')).lower().strip()
                        bbox = [float(item.get('x1', 0)), float(item.get('y1', 0)), float(item.get('x2', 0)), float(item.get('y2', 0))]
                    else:
                        continue

                    if class_name == 'person':
                        persons.append(bbox)
                    elif class_name in self.SEAT_DIVISIONS:
                        seats.append((bbox, class_name))
                return persons, seats

        # Trata o objeto Results nativo do YOLO
        if hasattr(result, 'boxes'):
            for box, cls in zip(result.boxes.xyxy, result.boxes.cls):
                if self.model is not None and hasattr(self.model, 'names'):
                    class_name = str(self.model.names[int(cls)]).lower().strip()
                else:
                    class_name = ''
                bbox = box.tolist()
                if class_name == 'person':
                    persons.append(bbox)
                elif class_name in self.SEAT_DIVISIONS:
                    seats.append((bbox, class_name))

        return persons, seats

    def __split_seat(self, seat_box, seat_type):
        x1, y1, x2, y2 = seat_box
        subdivisions = self.SEAT_DIVISIONS.get(seat_type, 1)
        width = (x2 - x1) / subdivisions
        return [(x1 + i * width, y1, x1 + (i + 1) * width, y2) for i in range(subdivisions)]

    def __calculate_box_area(self, box):
        x1, y1, x2, y2 = box
        return max(0.0, (x2 - x1)) * max(0.0, (y2 - y1))

    def __calculate_intersection_area(self, box1, box2):
        x1 = max(box1[0], box2[0])
        y1 = max(box1[1], box2[1])
        x2 = min(box1[2], box2[2])
        y2 = min(box1[3], box2[3])
        if x2 < x1 or y2 < y1:
            return 0.0
        return (x2 - x1) * (y2 - y1)

    def __filter_occupied_seats(self, result):
        persons, seats = self.__filter_boxes(result)
        available_seats_info = []

        for seat_box, seat_type in seats:
            subdivisions = self.__split_seat(seat_box, seat_type)
            occupancy = [False] * len(subdivisions)

            for person_box in persons:
                for i, section in enumerate(subdivisions):
                    inter_area = self.__calculate_intersection_area(person_box, section)
                    section_area = self.__calculate_box_area(section)
                    if section_area > 0 and inter_area / section_area >= self.ALLOWED_INTERSECTION_PERCENTAGE:
                        occupancy[i] = True

            if len(subdivisions) == 1:
                labels = ['lugar único']
            elif len(subdivisions) == 2:
                labels = ['lado esquerdo', 'lado direito']
            elif len(subdivisions) == 3:
                labels = ['lado esquerdo', 'meio', 'lado direito']
            else:
                labels = [f"parte {i+1}" for i in range(len(subdivisions))]

            subdivisions_info = [(subdivisions[i], labels[i], not occupancy[i]) for i in range(len(subdivisions))]
            available_seats_info.append((seat_type, seat_box, subdivisions_info))

        return available_seats_info

    def __draw_seat_subdivisions(self, frame, seats_info):
        for seat_type, _, subdivisions_info in seats_info:
            for box, label, is_available in subdivisions_info:
                x1, y1, x2, y2 = map(int, box)
                color = (0, 255, 0) if is_available else (0, 0, 255)
                cv2.rectangle(frame, (x1, y1), (x2, y2), color, 2)
                if is_available:
                    cv2.putText(frame, label, (x1 + 5, y1 + 20), cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
