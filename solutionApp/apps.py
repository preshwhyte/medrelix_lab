from django.apps import AppConfig


class SolutionappConfig(AppConfig):
    name = 'solutionApp'

    
    def ready(self):
        import solutionApp.signals


# from django.apps import AppConfig


# class SolutionAppConfig(AppConfig):
#     default_auto_field = "django.db.models.BigAutoField"
#     name = "solutionApp"

#     def ready(self):
#         import solutionApp.signals
