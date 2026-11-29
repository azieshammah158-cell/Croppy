from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from farms.models import Farm, Field, CropPlanting
from knowledge.models import Disease
from reports.models import DiseaseReport, Diagnosis, TreatmentRecommendation, ReportImage
from dashboard.models import OutbreakAlert
from accounts.models import Profile
import random
from datetime import date, timedelta


class Command(BaseCommand):
    help = "Seed the database with sample data for development"

    def add_arguments(self, parser):
        parser.add_argument(
            "--farms", type=int, default=3, help="Number of farms to create"
        )
        parser.add_argument(
            "--fields", type=int, default=5, help="Number of fields per farm"
        )
        parser.add_argument(
            "--crops", type=int, default=3, help="Number of crop plantings per field"
        )
        parser.add_argument(
            "--reports", type=int, default=10, help="Number of disease reports to create"
        )

    @transaction.atomic
    def handle(self, *args, **options):
        n_farms = options["farms"]
        n_fields = options["fields"]
        n_crops = options["crops"]
        n_reports = options["reports"]

        # Create profiles if none exist
        from django.contrib.auth.models import User
        farmer_user, _ = User.objects.get_or_create(
            username="farmer1", defaults={"is_staff": False, "is_superuser": False}
        )
        agronomist_user, _ = User.objects.get_or_create(
            username="agronomist1", defaults={"is_staff": False, "is_superuser": False}
        )
        admin_user, _ = User.objects.get_or_create(
            username="admin1", defaults={"is_staff": True, "is_superuser": True}
        )

        farmer_profile, _ = Profile.objects.get_or_create(user=farmer_user)
        farmer_profile.role = "farmer"
        farmer_profile.save(update_fields=["role"])

        agronomist_profile, _ = Profile.objects.get_or_create(user=agronomist_user)
        agronomist_profile.role = "agronomist"
        agronomist_profile.save(update_fields=["role"])

        admin_profile, _ = Profile.objects.get_or_create(user=admin_user)
        admin_profile.role = "admin"
        admin_profile.save(update_fields=["role"])

        # Create farms
        crops_affected = [
            "Wheat", "Corn", "Soybeans", "Rice", "Barley", "Potatoes"
        ]
        farms = []
        for i in range(n_farms):
            farm = Farm.objects.create(
                name=f"Farm {i+1}",
                owner=farmer_profile,
                location_name=f"Location {i+1}",
            )
            farms.append(farm)

        # Create fields and crop plantings
        for farm in farms:
            for j in range(n_fields):
                field = Field.objects.create(
                    name=f"Field {j+1}",
                    farm=farm,
                    soil_type=random.choice(
                        ["sandy", "clay", "loamy", "silty", "peat", "chalky"]
                    ),
                    area_hectares=round(random.uniform(1, 50), 2),
                    gps_lat=round(35 + random.uniform(-2, 2), 7),
                    gps_lng=round(-100 + random.uniform(-2, 2), 7),
                )

                # Crop plantings
                for k in range(n_crops):
                    crop_type = random.choice(crops_affected)
                    variety = f"{crop_type} Variety {k+1}"
                    planting_date = date(
                        2024, random.randint(1, 12), random.randint(1, 28)
                    )
                    expected_harvest = planting_date + timedelta(
                        days=random.randint(60, 180)
                    )
                    status = random.choice(
                        ["planted", "growing", "flowering", "fruiting"]
                    )

                    CropPlanting.objects.create(
                        field=field,
                        crop_type=crop_type,
                        variety=variety,
                        planting_date=planting_date,
                        expected_harvest_date=expected_harvest,
                        status=status,
                        area_hectares=round(random.uniform(1, 50), 2),
                    )

        # Create some diseases in the knowledge base
        disease_data = [
            {
                "name": "Early Blight",
                "scientific_name": "Alternaria solani",
                "description": "A common fungal disease affecting tomato and potato plants",
                "causes": "Fungal spores in soil, wet conditions, poor air circulation",
                "prevention": "Crop rotation, proper spacing, fungicide application",
                "treatment": "Remove affected leaves, apply copper-based fungicide",
            },
            {
                "name": "Rust",
                "scientific_name": "Puccinia spp.",
                "description": "Fungal disease causing orange-brown pustules on leaves",
                "causes": "Fungal spores spread by wind, high humidity",
                "prevention": "Resistant varieties, fungicide spray, improve drainage",
                "treatment": "Apply sulfur spray, improve air circulation",
            },
            {
                "name": "Powdery Mildew",
                "scientific_name": "Erysiphe spp.",
                "description": "White powdery growth on leaf surfaces",
                "causes": "Fungal spores, high humidity, poor ventilation",
                "prevention": "Neem oil spray, proper spacing, resistant varieties",
                "treatment": "Apply neem oil, remove affected leaves",
            },
            {
                "name": "Leaf Spot",
                "scientific_name": "Cercospora spp.",
                "description": "Dark spots with yellow halos on plant leaves",
                "causes": "Fungal bacteria, wet leaves, warm temperatures",
                "prevention": "Avoid overhead watering, crop rotation, fungicides",
                "treatment": "Apply chlorothalonil fungicide, remove affected tissue",
            },
        ]

        for disease_info in disease_data:
            Disease.objects.get_or_create(name=disease_info["name"], defaults=disease_info)

        # Create disease reports
        diseases = list(Disease.objects.all())
        if not diseases:
            diseases = [
                Disease.objects.get_or_create(name="Early Blight")[0],
                Disease.objects.get_or_create(name="Rust")[0],
                Disease.objects.get_or_create(name="Powdery Mildew")[0],
            ]

        severity_choices = [1, 2, 3, 4, 5]
        checklist_items = [
            "yellowing", "wilting", "spots", "mold", "blight",
            "rust", "canker", "other"
        ]

        for i in range(n_reports):
            # Pick a random farm and field
            farm = random.choice(farms)
            field = random.choice(farm.fields.all())
            
            # Get a related crop planting
            crop_planting = field.plantings.order_by("?").first()
            if not crop_planting:
                crop_planting = CropPlanting.objects.create(
                    field=field,
                    crop_type=random.choice(crops_affected),
                    variety="Sample Variety",
                    planting_date=date(2024, 1, 1),
                    expected_harvest_date=date(2024, 6, 1),
                    status="planted",
                    area_hectares=1.0,
                )

            # Random date in last 30 days
            date_observed = timezone.now() - timedelta(days=random.randint(0, 30))

            # Select random symptoms
            n_symptoms = random.randint(2, 5)
            selected_checklist = random.sample(checklist_items, n_symptoms)

            severity = random.choice(severity_choices)

            report = DiseaseReport.objects.create(
                reporter=farmer_profile,
                crop_planting=crop_planting,
                date_observed=date_observed,
                gps_lat=field.gps_lat,
                gps_lng=field.gps_lng,
                symptoms_free_text=f"Observed disease symptoms on {crop_planting.crop_type} at {field.name}",
                symptoms_checklist=selected_checklist,
                severity=severity,
                is_anonymous=random.choice([True, False]),
            )

            # Add some images (simulate)
            if random.choice([True, False]):
                ReportImage.objects.create(
                    report=report,
                    image=f"reports/images/report_{i+1}_1.jpg",
                    caption="Plant leaf showing symptoms",
                )

            # Run diagnosis (using dummy backend)
            from diagnosis.services import run_diagnosis
            result = run_diagnosis(f"reports/images/report_{i+1}_1.jpg")
            disease_slug = result.get("disease_slug", "healthy")

            # Create or update diagnosis
            diagnosis, created = Diagnosis.objects.get_or_create(
                report=report,
                defaults={
                    "predicted_disease": disease_slug,
                    "confidence": round(random.uniform(0.7, 0.95), 4),
                    "status": Diagnosis.DiagnosisStatusChoices.PREDICTED,
                    "recommended_treatment": f"Treatment for {disease_slug}",
                },
            )
            if not created:
                diagnosis.predicted_disease = disease_slug
                diagnosis.confidence = round(random.uniform(0.7, 0.95), 4)
                diagnosis.status = Diagnosis.DiagnosisStatusChoices.PREDICTED
                diagnosis.recommended_treatment = f"Treatment for {disease_slug}"
                diagnosis.save()

            # Create treatment recommendation
            TreatmentRecommendation.objects.get_or_create(
                disease=disease_slug,
                defaults={
                    "treatment": f"Standard treatment for {disease_slug}",
                    "category": "Chemical",
                    "effectiveness_rating": random.randint(3, 5),
                },
            )

        # Create some outbreak alerts
        # Check for reports with same disease within threshold
        for disease in Disease.objects.all()[:3]:
            recent_reports = DiseaseReport.objects.filter(
                diagnosis__predicted_disease=disease.name,
                date_observed__gte=timezone.now() - timedelta(days=14),
            ).count()
            
            if recent_reports >= 3:
                # Check if alert already exists
                alert, created = OutbreakAlert.objects.get_or_create(
                    disease_name=disease.name,
                    defaults={
                        "min_reports": 3,
                        "max_days": 14,
                        "max_km": 50,
                        "current_report_count": recent_reports,
                    },
                )
                if created or alert.current_report_count != recent_reports:
                    alert.current_report_count = recent_reports
                    alert.save()

        self.stdout.write(
            self.style.SUCCESS(
                f"Successfully seeded database with {n_farms} farms, "
                f"{n_fields} fields each, {n_crops} crops each, "
                f"and {n_reports} disease reports"
            )
        )