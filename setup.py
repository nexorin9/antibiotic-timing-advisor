"""
Antibiotic-Timing-Advisor
围手术期抗生素给药时机分析工具

打包配置
"""
from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as fh:
    long_description = fh.read()

setup(
    name="antibiotic-timing-advisor",
    version="0.1.0",
    author="Xunhuan Medical CC",
    author_email="",
    description="围手术期抗生素给药时机CDS - 将HIS手术排班与药房发药记录关联，检测切皮前抗生素给药时机偏差",
    long_description=long_description,
    long_description_content_type="text/markdown",
    url="https://github.com/xunhuan-med/antibiotic-timing-advisor",
    packages=find_packages(exclude=["tests", "scripts"]),
    classifiers=[
        "Development Status :: 4 - Beta",
        "Intended Audience :: Healthcare Industry",
        "Topic :: Scientific/Engineering :: Medical Science Apps.",
        "License :: OSI Approved :: MIT License",
        "Programming Language :: Python :: 3",
        "Programming Language :: Python :: 3.10",
        "Programming Language :: Python :: 3.11",
        "Programming Language :: Python :: 3.12",
        "Operating System :: OS Independent",
    ],
    python_requires=">=3.10",
    install_requires=[
        "click>=8.1.0",
        "rich>=13.7.0",
        "sqlalchemy>=2.0.0",
        "pandas>=2.0.0",
        "pyyaml>=6.0",
        "openai>=1.0.0",
        "anthropic>=0.18.0",
        "jinja2>=3.1.0",
    ],
    extras_require={
        "dev": [
            "pytest>=7.0.0",
            "pytest-cov>=4.0.0",
            "ruff>=0.1.0",
        ],
        "postgres": [
            "psycopg2-binary>=2.9.0",
        ],
    },
    entry_points={
        "console_scripts": [
            "antibiotic-advisor=cli:cli",
        ],
    },
    include_package_data=True,
    package_data={
        "": ["data/*.csv", "templates/*.html", "*.png"],
    },
    zip_safe=False,
)