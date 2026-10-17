from mission_control.missions.mission import Mission

class TestRecognizeObjectMission(Mission):

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.has_recognized = False

    # def analyze_positions(self, recognized_objects, drink_name):
    #         total_objects = len(recognized_objects)
    #         positions_info = []

    #         for i, obj in enumerate(recognized_objects):
    #             if total_objects == 1:
    #                 center_x = (obj.x1 + obj.x2) / 2
    #                 if center_x < 640 / 3:
    #                     relative_position = "Esquerda"
    #                 elif center_x < 2 * 640 / 3:
    #                     relative_position = "Centro"
    #                 else:
    #                     relative_position = "Direita"

    #                 position_desc = f"{obj.name}: {relative_position}"

    #             elif total_objects == 2:
    #                 position_desc = f"{obj.name}: {'Esquerda' if i == 0 else 'Direita'}"

    #             else:
    #                 middle = total_objects / 2
    #                 if i < middle:
    #                     position_desc = f"{obj.name}: Esquerda"
    #                 elif i > middle:
    #                     position_desc = f"{obj.name}: Direita"
    #                 else:
    #                     position_desc = f"{obj.name}: Centro"

    #             positions_info.append(position_desc)
    #             break

    #         return positions_info
    
    def analyze_positions(self, recognized_objects, drink_name):
        target_obj = None
        for obj in recognized_objects:
            if obj.name.lower() == drink_name.lower():
                target_obj = obj
                break

        if not target_obj:
            return [f"{drink_name} não está na imagem"]

        total_objects = len(recognized_objects)
        index = recognized_objects.index(target_obj)

        if total_objects == 1:
            center_x = (target_obj.x1 + target_obj.x2) / 2
            if center_x < 640 / 3:
                relative_position = "Esquerda"
            elif center_x < 2 * 640 / 3:
                relative_position = "Centro"
            else:
                relative_position = "Direita"
            position_desc = f"{target_obj.name}: {relative_position}"

        elif total_objects == 2:
            position_desc = f"{target_obj.name}: {'Esquerda' if index == 0 else 'Direita'}"

        else:
            middle = total_objects / 2
            if index < middle:
                position_desc = f"{target_obj.name}: Esquerda"
            elif index > middle:
                position_desc = f"{target_obj.name}: Direita"
            else:
                position_desc = f"{target_obj.name}: Centro"

        return [position_desc]


    def execute(self):
        self.has_recognized = self.skills_manager.execute("RecognizeObject")

        if self.has_recognized:
            recognized_objects = self.skills_manager.get_skill_object("RecognizeObject").get_recognized_objects()

            if len(recognized_objects) != 0:
                print(recognized_objects)
                #OLHAR SE ESSA FORMA DE VISUALIZAÇÃO FICA MELHOR
                # for obj in recognized_objects:
                #     print(f" - {obj.name} ({obj.x1}, {obj.y1}, {obj.x2}, {obj.y2})")

                drink_name = "Pantry Items - Coffe-Filter"
                positions_info = self.analyze_positions(recognized_objects, drink_name)
                print("Posições identificadas:")
                for pos in positions_info:
                    print(f" - {pos}")

                # exit(0)
            else:
                self.has_recognized = False
