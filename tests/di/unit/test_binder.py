from pydetta.di import Binder

class Interface: pass
class Implementation(Interface): pass

def test_binder_records_class_mapping():
    binder = Binder()
    binder.bind(Interface, Implementation)
    assert binder.mappings[Interface] == Implementation

def test_binder_records_instance_mapping():
    binder = Binder()
    instance = Implementation()
    binder.bind(Implementation, to=instance)
    assert binder.mappings[Implementation] is instance

def test_binder_overwrites_existing_binding():
    binder = Binder()
    binder.bind(str, to="first")
    binder.bind(str, to="second")
    assert binder.mappings[str] == "second"