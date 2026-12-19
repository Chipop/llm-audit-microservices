from django.contrib import admin

from .models import Answer, HumanLabel, Run, Score, TestCase

admin.site.register(TestCase)
admin.site.register(Run)
admin.site.register(Answer)
admin.site.register(Score)
admin.site.register(HumanLabel)
