"""Team role inference needs concrete evidence and gives each person at most their top two roles."""

from sevasetu.api.routes.tools import infer_roles


def F(*pairs):
    return [("skill" if k is None else k, v) for k, v in pairs]


def test_illustration_is_a_designer_not_a_developer():
    facts = F((None, "Digital illustration"), (None, "Basic graphic design (Canva, Adobe Photoshop)"),
              (None, "Photography"), (None, "Basic research"), (None, "Microsoft Office (Word, Excel, PowerPoint)"),
              (None, "Event organization for cultural festivals"), (None, "Languages: Telugu"))
    roles = infer_roles(facts)
    assert "designer" in roles and "developer" not in roles and "presenter" not in roles
    assert len(roles) <= 2


def test_language_lines_alone_give_no_role():
    assert infer_roles(F((None, "Languages: Hindi"), (None, "cricket playing"))) == frozenset()


def test_a_developer_with_projects_gets_developer_and_at_most_one_more():
    facts = F(("project", "Built a React web app for a school"), (None, "Python"), (None, "SQL"),
              (None, "Public speaking"), (None, "Canva"), (None, "Event planning"))
    roles = infer_roles(facts)
    assert "developer" in roles and len(roles) <= 2


def test_weak_adjacent_evidence_is_not_enough():
    assert infer_roles(F((None, "Microsoft Excel"))) == frozenset()


def test_a_clear_second_role_is_kept_even_when_the_first_is_much_stronger():
    # A strong organiser who also lists public speaking must still count as a presenter, or adult teams lose a role.
    facts = [("skill", "Event organization"), ("skill", "Schedule planning"), ("skill", "Project management"),
             ("skill", "Public speaking")]
    assert {"organiser", "presenter"} <= infer_roles(facts)
