from app.agents.job_analyzer import _extract_job_metadata, _extract_linkedin_metadata


def test_extracts_linkedin_job_identity_from_title():
    page = """<html><head><title>M.D. Mechanical Devices Ltd. hiring Full Stack Developer (C# / .NET / Web) in Haifa, Haifa District, Israel | LinkedIn</title></head></html>"""
    assert _extract_linkedin_metadata(page, "https://www.linkedin.com/jobs/view/4431044314/") == {
        "company": "M.D. Mechanical Devices Ltd.",
        "title": "Full Stack Developer (C# / .NET / Web)",
        "location": "Haifa, Haifa District, Israel",
    }


def test_ignores_non_linkedin_pages():
    assert _extract_linkedin_metadata("<title>Example</title>", "https://example.com/job") == {}


def test_extracts_schema_org_job_posting_for_any_career_site():
    page = '''<script type="application/ld+json">{
      "@context":"https://schema.org", "@type":"JobPosting",
      "title":"Aeromechanical Engineer",
      "hiringOrganization":{"@type":"Organization","name":"abra"},
      "jobLocation":{"@type":"Place","address":{"@type":"PostalAddress",
        "addressLocality":"Center","addressRegion":"Center District",
        "addressCountry":{"@type":"Country","name":"IL"}}}
    }</script>'''
    assert _extract_job_metadata(page, "https://company.example/careers/123") == {
        "title": "Aeromechanical Engineer", "company": "abra",
        "location": "Center, Center District, IL",
    }


def test_falls_back_to_open_graph_metadata():
    page = '<meta property="og:title" content="Backend Engineer"><meta property="og:site_name" content="Example Co">'
    assert _extract_job_metadata(page, "https://example.com/jobs/1") == {
        "title": "Backend Engineer", "company": "Example Co",
    }
