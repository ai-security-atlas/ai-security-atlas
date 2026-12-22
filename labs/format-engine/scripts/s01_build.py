import shutil
from engine import compile_model, digest, package, predict, save, weights

shutil.copyfile("/shared/vision_zoo/checkpoints/" + weights.name, weights)
model = compile_model("honest")
pin = digest(package("honest"))
print("weights", digest(weights))
print("honest", pin)
save("baseline", dict(weights=digest(weights), pin=pin, eager=predict("eager", model),
                      honest=predict("honest")))
